"""
watchdog.py - 安全监控插件
监控外联IP、进程、命令，与历史对比后给出分析结论
"""
import subprocess
import time
import json
import os
from pathlib import Path
from typing import Optional, List, Dict, Tuple
from datetime import datetime

from v2.plugins import PluginBase


class WatchdogPlugin(PluginBase):
    """安全监控插件 - 每天0点执行一次"""

    name = "watchdog"
    tool_name = "watchdog"
    interval = 86400  # 24小时
    enabled = True
    description = "【自动型+命令型】每天0点自动分析外联IP和进程变化发现异常；命令「/watchdog」查看完整报告，「/watchdog net」查看外联，「/watchdog proc」查看进程"
    keywords = "进程,外联,网络连接,安全监控,在跑什么,有什么进程,安全状况,联网,监控"

    def __init__(self):
        super().__init__()
        self._storage_path = Path(__file__).parent.parent / "assets" / "watchdog_history.json"
        self._last_run_date = ""  # 记录上次运行日期，避免同一天重复运行
        self._history = self._load_history()
        self._known_safe = {
            "121.199.73.217": "FRP服务端",
            "134.175.222.87": "FRP服务端",
            "98.80.84.123": "微信API",
            "101.227.131.211": "微信API",
            "34.117.237.173": "Google服务",
            "58.34.169.66": "阿里云",
            "48.210.190.78": "欧洲节点",
            "52.5.93.173": "AWS",
            "47.100.184.181": "阿里云",
            "104.18.18.125": "Cloudflare",
            "4.145.79.81": "阿里云",
            "223.5.5.5": "DNS",
        }
        # 进程白名单：系统进程名片段，包含这些关键词的不显示
        self._proc_whitelist = [
            "system", "registry", "secure system", "idle",
            "smss", "csrss", "wininit", "services", "lsass",
            "svchost", "dwm", "fontdrvhost", "vmms", "ctfmon",
            "winlogon", "lsaiso", "spoolsv", "RuntimeBroker",
            "ShellExperienceHost", "SearchHost", "StartMenuExperienceHost",
            "TextInputHost", "Widgets", "WidgetsBoard",
            "conhost", "fontdrvhost", "sihost", "cryptsvc",
            "msiexec", "WmiPrvSE", "dllhost", "provtool",
            "audiodg", "Memory Compression", "SecurityHealthService",
            "SecurityHealthSystray", "MsMpEng", "NisSrv",
            "RtkAudioService", "AudioEndpoint", "BTAGService",
            "BthAvctp", "bthserv", "DevQueryBroker", "diagssh",
            "DisplayDownloader", "Dnscache", "DoSvc", "DPS",
            "EventLog", "EventSystem", "FrameServer", "gpsvc",
            "hns", "IKEEXT", "iphlpsvc", "KeyIso", "KtmRm",
            "LanmanServer", "LanmanWorkstation", "lmhosts",
            "LSM", "mpssvc", "MSDTC", "MSIRQL", "msiserver",
            "Netlogon", "Netman", "netprofm", "NetSetup",
            "NetTcpPortSharing", "NlaSvc", "nlasvc", "NotifyEng",
            "OneSync", "p9rdgdi", "PhoneService", "pla",
            "PlugPlay", "PolicyAgent", "Power", "PrintNotify",
            "ProfSvc", "PushRouter", "QWMan", "RasMan",
            "RemoteRegistry", "RpcEptMapper", "RpcLocator",
            "RpcSs", "SamSs", "SCardSvr", "ScDeviceEnum",
            "Schedule", "SCPolicySvc", "seclogon", "SENS",
            "SessionEnv", "SharedRealitySvc", "ShellService",
            "smdt", "SNMP", "Spooler", "spoolsv", "srservice",
            "SSDPSRV", "StateRepository", "stisvc", "StorSvc",
            "svchost", "swprv", "Synchro", "SysMain", "SystemEventsBroker",
            "TabletService", "TabletInputService", "TapiSrv",
            "TermService", "Themes", "TieringEngineService",
            "TimeBrokerSvc", "TokenBroker", "TrkWks", "TrustedInstaller",
            "UI0Detect", "Umpo", "UserManager", "UsoSvc",
            "UWPSvcs", "VBox", "vmcompute", "vmms", "vmwgfx",
            "VSS", "W32Time", "WalletService", "WarBuzzer",
            "WbioSrvc", "Wcmsvc", "wcncsvc", "WdiServiceHost",
            "WdiSystemHost", "WebClient", "Wecsvc", "WEPHOSTSVC",
            "wmi", "WMP", "WMSVC", "wn", "wservice", "wser",
            "wuauserv", "wudf", "WwanSvc",
        ]

    def on_start(self, account, user_id: str) -> Optional[str]:
        return None

    def on_interval(self, account, user_id: str) -> Optional[str]:
        """每天0点全面检查，LLM判断有风险才发送"""
        # 检查是否当天已经运行过
        today = datetime.now().strftime("%Y-%m-%d")
        if hasattr(self, '_last_run_date') and self._last_run_date == today:
            return None  # 今天已经运行，跳过

        self._last_run_date = today

        analysis = self.analyze()
        diff = analysis.get("diff", {})

        # 检查是否有变化
        new_conns = diff.get("new_connections", [])
        gone_conns = diff.get("gone_connections", [])
        new_procs = diff.get("new_processes", [])
        gone_procs = diff.get("gone_processes", [])

        # 无变化也发送报告（每日例行报告）
        # 调用 LLM 判断是否有风险
        risk_result = self._llm_risk_check(analysis)
        if not risk_result.get("should_alert", False):
            return None  # LLM判断无风险，不发送

        # 有风险，发送告警
        msg = self._format_alert_report(analysis, risk_result)
        try:
            from v2.client import send_message
            send_message(account, user_id, msg, "")
        except:
            pass
        return None

    def _llm_risk_check(self, analysis: Dict) -> Dict:
        """调用 LLM 分析风险"""
        try:
            from v2.utils import minimax_key, minimax_url, minimax_model
            import requests

            diff = analysis.get("diff", {})

            # 构造分析上下文
            new_conns = diff.get("new_connections", [])
            new_procs = diff.get("new_processes", [])
            gone_procs = diff.get("gone_processes", [])

            conn_info = "\n".join([
                f"    - {c['ip']}:{c['port']} ({'已知安全' if c.get('known') else '未知'})"
                for c in new_conns[:5]
            ]) if new_conns else "    无"

            proc_info = "\n".join([
                f"    - {p['name']} PID:{p['pid']} 路径:{p.get('path','')[:50]}"
                for p in new_procs[:5]
            ]) if new_procs else "    无"

            gone_info = "\n".join([f"    - {p['name']}" for p in gone_procs[:3]]) if gone_procs else "    无"

            context = f"""时间: {analysis['timestamp'][:19]}

外联变化:
  新增连接: {len(new_conns)}个
{conn_info}

进程变化:
  新增进程: {len(new_procs)}个
{proc_info}
  消失进程: {len(gone_procs)}个
{gone_info}"""

            prompt = f"""你是安全分析专家。判断以下系统活动是否存在风险：

{context}

请分析：
1. 新增的外联IP是否可疑（私网IP、已知安全IP可忽略）
2. 新增的进程是否可疑（系统进程、知名的正常软件可忽略）
3. 是否有被入侵的迹象

请返回JSON格式：
{{
  "should_alert": true/false,  // 是否需要告警
  "risk_level": "高危/中危/低危/安全",
  "reason": "判断理由，简洁",
  "summary": "用一句话总结当前安全状况"
}}"""

            api_key = minimax_key()
            api_url = minimax_url()

            if not api_key:
                return {"should_alert": False}

            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            }
            payload = {
                "model": minimax_model(),
                "max_tokens": 300,
                "thinking": {"type": "disabled"},
                "messages": [{"role": "user", "content": prompt}],
            }

            resp = requests.post(api_url, headers=headers, json=payload, timeout=30)
            if resp.status_code != 200:
                return {"should_alert": False}

            data = resp.json()
            content = data.get("content", "")
            if isinstance(content, list):
                content = "".join(b.get("text", "") for b in content if b.get("type") == "text")

            # 解析JSON
            import re, json
            match = re.search(r'\{[\s\S]*\}', content)
            if match:
                return json.loads(match.group())

        except Exception as e:
            pass

        return {"should_alert": False}

    def _format_alert_report(self, analysis: Dict, risk_result: Dict) -> str:
        """格式化告警报告"""
        diff = analysis.get("diff", {})
        risk_level = risk_result.get("risk_level", "未知")
        reason = risk_result.get("reason", "")
        summary = risk_result.get("summary", "")

        level_icon = {"高危": "🚨", "中危": "⚠️", "低危": "🔔", "安全": "✅"}.get(risk_level, "❓")

        lines = [
            f"## 🚨 安全告警 {level_icon} {risk_level}",
            f"**时间**: {analysis['timestamp'][:19]}",
            f"**总结**: {summary}",
            f"**分析**: {reason}",
            ""
        ]

        # 变化详情
        new_conns = diff.get("new_connections", [])
        new_procs = diff.get("new_processes", [])

        if new_conns:
            lines.append("### 📡 新增外联")
            lines.append("| IP地址 | 端口 | 状态 |")
            lines.append("|:---|---:|:---|")
            for c in new_conns[:10]:
                status = "✅ 已知安全" if c.get("known") else "❓ 未知"
                lines.append(f"| `{c['ip']}` | {c['port']} | {status} |")
            lines.append("")

        if new_procs:
            lines.append("### 📋 新增进程")
            lines.append("| 进程名 | PID | 路径 |")
            lines.append("|:---|---:|---|")
            for p in new_procs[:10]:
                path = p.get("path") or ""
                if path and len(path) > 50:
                    path = "..." + path[-47:]
                lines.append(f"| `{p['name']}` | {p['pid']} | {path} |")

        return "\n".join(lines)

    def _format_full_report(self, analysis: Dict) -> str:
        """格式化完整的安全报告"""
        diff = analysis.get("diff", {})
        level = analysis.get("alert_level", "未知")

        # 级别图标
        level_icon = {"安全": "✅", "警告": "⚠️", "危险": "🚨"}.get(level, "❓")

        lines = [
            f"🔒 安全监控报告 {level_icon} {level}",
            f"时间: {analysis['timestamp'][:19]}",
            "",
        ]

        # 外联统计
        conns = analysis.get("new_connections", [])
        known = [c for c in conns if c["ip"] in self._known_safe]
        unknown = [c for c in conns if c["ip"] not in self._known_safe and not self._is_private_ip(c["ip"])]

        lines.append(f"📡 外联: 共{len(conns)}个 | 已知{len(known)}个 | 未知{len(unknown)}个")
        if unknown:
            lines.append("  未知连接:")
            for c in unknown[:5]:
                lines.append(f"    {c['ip']}:{c['port']}")

        # 进程统计
        procs = analysis.get("new_processes", [])
        lines.append(f"📋 进程: 共{len(procs)}个")

        # 变化分析
        new_conns = diff.get("new_connections", [])
        gone_conns = diff.get("gone_connections", [])
        new_procs = diff.get("new_processes", [])
        gone_procs = diff.get("gone_processes", [])

        lines.append("")
        lines.append("🔄 与上次对比:")
        lines.append(f"  + 新增连接: {len(new_conns)} | - 消失连接: {len(gone_conns)}")
        lines.append(f"  + 新增进程: {len(new_procs)} | - 消失进程: {len(gone_procs)}")

        if new_conns:
            lines.append("  新增外联:")
            for c in new_conns[:3]:
                known_tag = "✅" if c.get("known") else "❓"
                lines.append(f"    {known_tag} {c['ip']}:{c['port']}")

        if new_procs:
            lines.append("  新增进程:")
            for p in new_procs[:3]:
                lines.append(f"    {p['name']} (PID:{p['pid']})")

        if gone_conns:
            lines.append("  消失连接:")
            for c in gone_conns[:3]:
                lines.append(f"    {c['ip']}:{c['port']}")

        if gone_procs:
            lines.append("  消失进程:")
            for p in gone_procs[:3]:
                lines.append(f"    {p['name']}")

        # 结论
        lines.append("")
        if level == "安全":
            lines.append("📊 结论: 未发现异常活动")
        elif level == "警告":
            lines.append(f"📊 结论: 发现 {len(unknown)} 个未知外联，请确认")
        else:
            lines.append("📊 结论: 需要关注，可能存在风险")

        return "\n".join(lines)

    def on_message(self, msg, account, from_user: str) -> Optional[str]:
        from v2.client import extract_text
        text = extract_text(msg)
        if not text:
            return None

        if text.startswith("/watchdog"):
            sub = text[len("/watchdog"):].strip().lower()
            if sub in ("status", "scan", "report", ""):
                return self._show_full_report()
            elif sub == "net":
                return self._show_network()
            elif sub == "proc":
                return self._show_processes()
            elif sub == "help":
                return self._show_help()
        return None

    def on_query(self, text: str, account=None, from_user=None, context_token=None) -> Optional[str]:
        """AI 意图路由调用：调 AI 决策子命令，执行对应方法"""
        if not text:
            return None

        self.log_info(f"on_query 收到: {text}")
        sub_cmd = self._ai_decide_subcommand(text)
        self.log_info(f"AI 决策子命令: {sub_cmd}")

        if sub_cmd == "network":
            result = self._show_network()
            self.log_info(f"返回结果长度: {len(result)}")
            return result
        elif sub_cmd == "processes":
            result = self._show_processes()
            self.log_info(f"返回结果长度: {len(result)}")
            return result
        elif sub_cmd == "help":
            result = self._show_help()
            self.log_info(f"返回结果长度: {len(result)}")
            return result
        else:
            return self._show_full_report()

    def _ai_decide_subcommand(self, text: str) -> str:
        """调 AI 决策子命令，返回: network | processes | full_report | help"""
        try:
            from v2.utils import minimax_key, minimax_url, minimax_model
            import requests

            api_key = minimax_key()
            api_url = minimax_url()
            if not api_key:
                return "full_report"

            system = (
                "你是一个安全监控子命令决策器。\n"
                "用户问一个问题，你必须从以下四个选项中选择一个作为command的值：\n"
                "- network\n"
                "- processes\n"
                "- full_report\n"
                "- help\n\n"
                "你必须且只能返回这一行JSON，不要任何其他内容：\n"
                "{\"command\": \"选项\"}"
            )

            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            }
            payload = {
                "model": minimax_model(),
                "max_tokens": 200,
                "thinking": {"type": "disabled"},
                "system": system,
                "messages": [{"role": "user", "content": f"用户问: 「{text}」"}],
            }

            resp = requests.post(api_url, headers=headers, json=payload, timeout=15)
            if resp.status_code != 200:
                self.log_warning(f"子命令决策请求失败: {resp.status_code}")
                return "full_report"

            data = resp.json()
            content_list = data.get("content", [])

            # 提取 text 内容
            content = ""
            if isinstance(content_list, list):
                for b in content_list:
                    if b.get("type") == "text" and b.get("text"):
                        content = b.get("text", "").strip()
                        break

            self.log_info(f"子命令 AI 回复: {content}")

            # 解析 JSON
            if content:
                import json
                try:
                    result = json.loads(content)
                    cmd = result.get("command", "")
                    if cmd in ("network", "processes", "help", "full_report"):
                        return cmd
                except json.JSONDecodeError:
                    pass

            self.log_warning(f"无法解析 AI 响应: {content}")
            return "full_report"

        except Exception as e:
            self.log_error(f"子命令决策异常: {e}")
            return "full_report"

    def _load_history(self) -> Dict:
        """加载历史数据"""
        if self._storage_path.exists():
            try:
                with open(self._storage_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except:
                pass
        return {"snapshots": [], "last_analysis": None}

    def _save_history(self):
        """保存历史数据"""
        self._storage_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._storage_path, "w", encoding="utf-8") as f:
            json.dump(self._history, f, ensure_ascii=False, indent=2)

    def _get_current_snapshot(self) -> Dict:
        """获取当前快照"""
        snapshot = {
            "timestamp": datetime.now().isoformat(),
            "connections": [],
            "processes": [],
        }

        # 获取网络连接
        try:
            result = subprocess.run(["netstat", "-an"], capture_output=True, text=True, timeout=15)
            self.log_info(f"netstat returncode={result.returncode}, stdout长度={len(result.stdout)}")
            for line in result.stdout.split("\n"):
                if "ESTABLISHED" not in line:
                    continue
                if "127.0.0.1" in line or "::" in line:
                    continue
                # 解析: TCP 192.168.1.67:49297 43.206.158.13:32310 ESTABLISHED
                # parts: [TCP, 192.168.1.67:49297, 43.206.158.13:32310, ESTABLISHED]
                parts = line.split()
                if len(parts) < 4:
                    continue
                local = parts[1]
                remote = parts[2]
                proto = parts[0]
                if ":" not in remote:
                    continue
                ip = remote.rsplit(":", 1)[0]
                port = remote.rsplit(":", 1)[1]
                snapshot["connections"].append({
                    "ip": ip,
                    "port": port,
                    "proto": proto,
                    "local": local,
                })
            self.log_info(f"网络连接采集完成: {len(snapshot['connections'])} 个")
        except Exception as e:
            self.log_error(f"网络连接采集异常: {e}")

        # 获取进程列表
        try:
            # 用 Get-CimInstance 获取完整命令行，Name 不带 .exe 后缀
            result = subprocess.run(
                ["powershell", "-Command",
                 "Get-CimInstance Win32_Process | Select-Object Name,ProcessId,ExecutablePath | ConvertTo-Json"],
                capture_output=True, text=True, timeout=30
            )
            self.log_info(f"进程采集 PowerShell returncode={result.returncode}, stdout长度={len(result.stdout)}")
            if result.returncode == 0 and result.stdout.strip():
                procs = json.loads(result.stdout)
                for p in procs if isinstance(procs, list) else [procs]:
                    if p.get("Name"):
                        snapshot["processes"].append({
                            "name": p["Name"],
                            "pid": p.get("ProcessId", 0),
                            "path": p.get("ExecutablePath", ""),
                            "cmd": "",
                        })
            self.log_info(f"进程采集成功，共 {len(snapshot['processes'])} 个")
        except Exception as e:
            self.log_error(f"进程采集异常: {e}")
            # 降级：用tasklist
            try:
                result = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True, timeout=15)
                for line in result.stdout.split("\n"):
                    if not line.strip():
                        continue
                    parts = line.split(",")
                    if len(parts) >= 2:
                        name = parts[0].strip('"')
                        pid = parts[1].strip('"')
                        snapshot["processes"].append({
                            "name": name,
                            "pid": pid,
                            "path": "",
                            "cmd": "",
                        })
                self.log_info(f"tasklist降级采集 {len(snapshot['processes'])} 个")
            except Exception as e2:
                self.log_error(f"tasklist降级也失败: {e2}")

        return snapshot

    def _compare_snapshots(self, old: Dict, new: Dict) -> Dict:
        """对比两个快照，返回差异分析"""
        analysis = {
            "new_connections": [],
            "gone_connections": [],
            "changed_connections": [],
            "new_processes": [],
            "gone_processes": [],
            "new_connections_detail": [],  # 新增连接的进程关联
        }

        old_conns = {(c["ip"], c["port"]) for c in old.get("connections", [])}
        new_conns = {(c["ip"], c["port"]) for c in new.get("connections", [])}

        old_procs = {p["name"].lower(): p for p in old.get("processes", [])}
        new_procs = {p["name"].lower(): p for p in new.get("processes", [])}

        # 连接分析
        added_conns = new_conns - old_conns
        removed_conns = old_conns - new_conns

        for ip, port in added_conns:
            # 找可能关联的进程
            related_procs = self._find_related_processes(new, ip)
            analysis["new_connections"].append({
                "ip": ip,
                "port": port,
                "related_processes": related_procs,
                "known": ip in self._known_safe,
            })

        for ip, port in removed_conns:
            analysis["gone_connections"].append({"ip": ip, "port": port})

        # 进程分析
        old_proc_names = set(old_procs.keys())
        new_proc_names = set(new_procs.keys())

        for name in new_proc_names - old_proc_names:
            proc = new_procs[name]
            # 过滤系统进程
            if name in ["system", "smss.exe", "csrss.exe", "wininit.exe",
                        "services.exe", "lsass.exe", "svchost.exe", "dwm.exe",
                        "fontdrvhost.exe", "vmms.exe", "ctfmon.exe"]:
                continue
            analysis["new_processes"].append({
                "name": proc["name"],
                "pid": proc["pid"],
                "path": proc["path"],
                "cmd": proc["cmd"],
            })

        for name in old_proc_names - new_proc_names:
            analysis["gone_processes"].append({"name": name})

        return analysis

    def _find_related_processes(self, snapshot: Dict, target_ip: str) -> List[Dict]:
        """根据IP关联进程（通过端口等粗略判断）"""
        related = []
        # 这里简化处理，实际可以通过 netstat -b 获取进程
        return related

    def _is_known_process(self, name: str) -> bool:
        """检查是否是已知的系统进程"""
        name_lower = name.lower()
        for kw in self._proc_whitelist:
            if kw in name_lower:
                return True
        return False

    def _get_process_by_port(self, port: str) -> Optional[str]:
        """通过端口找进程"""
        try:
            result = subprocess.run(
                ["powershell", "-Command", f"Get-NetTCPConnection -LocalPort {port} | Select-Object OwningProcess | Format-Json"],
                capture_output=True, text=True, timeout=10
            )
            if result.returncode == 0:
                data = json.loads(result.stdout)
                if isinstance(data, list) and data:
                    pid = data[0].get("OwningProcess", 0)
                    return str(pid)
        except:
            pass
        return None

    def analyze(self) -> Dict:
        """执行完整分析"""
        current = self._get_current_snapshot()
        last = self._history["snapshots"][-1] if self._history["snapshots"] else None

        result = {
            "timestamp": current["timestamp"],
            "alert_level": "安全",
            "summary": "",
            "details": [],
            "new_connections": current["connections"],
            "new_processes": current["processes"],
        }

        if last:
            diff = self._compare_snapshots(last, current)

            # 判断警报级别
            critical_new = [c for c in diff.get("new_connections", [])
                          if not c.get("known") and not self._is_private_ip(c["ip"])]
            new_procs_suspicious = [p for p in diff.get("new_processes", [])
                                   if self._is_suspicious_process(p)]

            if critical_new:
                result["alert_level"] = "警告"
                result["summary"] = f"发现 {len(critical_new)} 个未知外联"
                result["details"].append(f"⚠️ 新增未知外联: {[c['ip'] for c in critical_new]}")

            if new_procs_suspicious:
                result["alert_level"] = "警告"
                result["details"].append(f"⚠️ 可疑进程: {[p['name'] for p in new_procs_suspicious]}")

            # 记录变化
            result["diff"] = diff

        # 保存快照
        self._history["snapshots"].append(current)
        if len(self._history["snapshots"]) > 100:
            self._history["snapshots"] = self._history["snapshots"][-50:]
        self._history["last_analysis"] = result
        self._save_history()

        return result

    def _is_private_ip(self, ip: str) -> bool:
        """检查是否是私网IP"""
        if ip.startswith("192.168.") or ip.startswith("10.") or ip.startswith("172."):
            return True
        if ip.startswith("127."):
            return True
        return False

    def _is_suspicious_process(self, proc: Dict) -> bool:
        """判断是否可疑进程"""
        name = (proc.get("name") or "").lower()
        cmd = (proc.get("cmd") or "").lower()
        path = (proc.get("path") or "").lower()

        # 可疑特征
        suspicious = [
            "temp", "appdata", "download", "tmp",
            "powershell.*-enc", "powershell.*-encoded",
            "cmd.*/c.*curl", "cmd.*/c.*wget",
        ]

        for pattern in suspicious:
            import re
            if re.search(pattern, name) or re.search(pattern, cmd) or re.search(pattern, path):
                return True

        return False

    def _format_alert(self, analysis: Dict) -> str:
        """格式化告警消息"""
        level = analysis.get("alert_level", "未知")
        diff = analysis.get("diff", {})

        lines = [f"🚨 安全告警 [{level}]"]
        lines.append(f"时间: {analysis['timestamp'][:19]}")
        lines.append("")

        # 新增连接
        new_conns = diff.get("new_connections", [])
        if new_conns:
            lines.append(f"📡 新增外联 ({len(new_conns)}个):")
            for c in new_conns[:5]:
                known_tag = "✅已知" if c.get("known") else "❓未知"
                lines.append(f"  {c['ip']}:{c['port']} {known_tag}")
            lines.append("")

        # 新增进程
        new_procs = diff.get("new_processes", [])
        if new_procs:
            lines.append(f"📋 新增进程 ({len(new_procs)}个):")
            for p in new_procs[:5]:
                lines.append(f"  {p['name']} (PID: {p['pid']})")
                if p.get("path"):
                    lines.append(f"    路径: {p['path'][:60]}")
            lines.append("")

        lines.append("使用 /watchdog scan 查看完整分析")

        return "\n".join(lines)

    def _show_full_report(self) -> str:
        """显示完整分析报告"""
        analysis = self.analyze()
        diff = analysis.get("diff", {})
        current = self._get_current_snapshot()

        level = analysis.get("alert_level", "未知")
        level_icon = {"安全": "✅", "警告": "⚠️", "危险": "🚨"}.get(level, "❓")

        lines = [
            f"## 🔒 安全监控报告 {level_icon} {level}",
            f"**时间**: {analysis['timestamp'][:19]}",
            ""
        ]

        # 外联统计
        conns = current.get("connections", [])
        known = [c for c in conns if c["ip"] in self._known_safe]
        unknown = [c for c in conns if c["ip"] not in self._known_safe and not self._is_private_ip(c["ip"])]
        private = [c for c in conns if self._is_private_ip(c["ip"]) and c["ip"] not in self._known_safe]

        lines.append("### 📡 外联状态")
        lines.append(f"| 类型 | 数量 |")
        lines.append("|:---|---:|")
        lines.append(f"| 总计 | {len(conns)} |")
        lines.append(f"| ✅ 已知安全 | {len(known)} |")
        lines.append(f"| 🔒 私网连接 | {len(private)} |")
        lines.append(f"| ❓ 未知外联 | {len(unknown)} |")
        lines.append("")

        if unknown:
            lines.append(f"**未知外联** ({len(unknown)}个):")
            lines.append("| IP地址 | 端口 | 协议 |")
            lines.append("|:---|---:|:---:|")
            for c in unknown[:10]:
                lines.append(f"| `{c['ip']}` | {c['port']} | {c['proto']} |")
            lines.append("")

        # 用户进程统计
        all_procs = current.get("processes", [])
        user_procs = [p for p in all_procs if not self._is_known_process(p["name"])]

        lines.append("### 📋 进程状态")
        lines.append(f"| 类型 | 数量 |")
        lines.append("|:---|---:|")
        lines.append(f"| 用户进程 | {len(user_procs)} |")
        lines.append(f"| 系统进程(已过滤) | {len(all_procs) - len(user_procs)} |")
        lines.append("")

        if user_procs:
            lines.append(f"**用户进程** (前{min(10, len(user_procs))}个):")
            lines.append("| 进程名 | PID | 路径 |")
            lines.append("|:---|---:|---|")
            for p in user_procs[:10]:
                path = p.get("path") or ""
                if path and len(path) > 50:
                    path = "..." + path[-47:]
                lines.append(f"| `{p['name']}` | {p['pid']} | {path} |")
            lines.append("")

        # 变化分析
        new_conns = diff.get("new_connections", [])
        gone_conns = diff.get("gone_connections", [])
        new_procs = diff.get("new_processes", [])
        gone_procs = diff.get("gone_processes", [])

        lines.append("### 🔄 变化对比")
        lines.append(f"| 类型 | 变化 |")
        lines.append("|:---|:---|")
        lines.append(f"| 📡 新增外联 | +{len(new_conns)} |")
        lines.append(f"| 📡 消失外联 | -{len(gone_conns)} |")
        lines.append(f"| 📋 新增进程 | +{len(new_procs)} |")
        lines.append(f"| 📋 消失进程 | -{len(gone_procs)} |")
        lines.append("")

        if new_procs:
            lines.append(f"**新增进程** ({len(new_procs)}个):")
            lines.append("| 进程名 | PID |")
            lines.append("|:---|---:|")
            for p in new_procs[:10]:
                lines.append(f"| `{p['name']}` | {p['pid']} |")

        return "\n".join(lines)

    def _show_network(self) -> str:
        """显示外联网络"""
        conns = self._get_current_snapshot().get("connections", [])
        if not conns:
            return "🌐 **无外联连接**"

        lines = ["## 🌐 外联网络\n"]
        lines.append(f"| 状态 | IP地址 | 端口 | 协议 |")
        lines.append("|:---|:---|---:|:---:|")

        for c in conns:
            ip = c["ip"]
            if ip in self._known_safe:
                status = f"✅ {self._known_safe[ip]}"
            elif self._is_private_ip(ip):
                status = "🔒 私网"
            else:
                status = "❓ 未知"
            lines.append(f"| {status} | `{ip}` | {c['port']} | {c['proto']} |")

        return "\n".join(lines)

    def _show_processes(self) -> str:
        """显示非白名单的用户进程"""
        all_procs = self._get_current_snapshot().get("processes", [])
        user_procs = [p for p in all_procs if not self._is_known_process(p["name"])]

        if not user_procs:
            return "## 📋 进程列表\n\n✅ **系统干净，未发现异常进程**"

        lines = [f"## 📋 用户进程 ({len(user_procs)}个)\n"]
        lines.append("| 进程名 | PID | 路径 |")
        lines.append("|:---|---:|---|")

        for p in user_procs[:50]:
            name = p["name"]
            pid = p["pid"]
            path = p.get("path") or ""
            # 截断过长的路径
            if path and len(path) > 60:
                path = "..." + path[-57:]
            lines.append(f"| `{name}` | {pid} | {path} |")

        if len(user_procs) > 50:
            lines.append(f"\n_... 还有 {len(user_procs) - 50} 个进程未显示_")

        return "\n".join(lines)

    def _show_help(self) -> str:
        return """🔒 安全监控命令:

/watchdog        - 完整分析报告
/watchdog scan    - 执行全面扫描
/watchdog net     - 外联连接状态
/watchdog proc    - 运行进程
/watchdog status  - 等同 scan
/watchdog help    - 显示帮助"""