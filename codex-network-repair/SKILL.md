---
name: codex-network-repair
description: "Use when Codex or ChatGPT only works with a VPN or local proxy, stops working after Clash exits, or still fails after proxy settings changed. 适用于 Codex 或 ChatGPT 关闭 VPN、Clash 后打不开，或改完代理仍连不上的情况。"
---

# Codex 与 ChatGPT 网络排查

先区分当前网络能否直连、应用是否被指定使用代理，以及运行中的进程是否已经加载新设置。VPN 系统隧道和本机 HTTP 代理会在不同层影响路径。

## 复现并定位

1. 确认失败的是 Codex 桌面端、Codex 命令行、IDE 扩展还是 ChatGPT 网页，记录应用报错及发生时代理是否在运行。优先在用户发生故障的设备和网络上测试。
2. 对同一地址比较不使用显式代理的请求与通过已确认代理端口的请求。用真实端口替换变量。诊断时可以用一个确认未监听的测试端口模拟代理退出，无需停掉用户的代理。下面适用于 HTTP 代理。

   ```bash
   probe() {
     curl -q -sS --connect-timeout 5 --max-time 12 -o /dev/null \
       -w 'HTTP=%{http_code} TCP=%{time_connect} TLS=%{time_appconnect}\n' "$@"
   }
   probe --noproxy '*' https://chatgpt.com/
   probe --noproxy '*' https://auth.openai.com/
   if [ -n "${LOCAL_PROXY_URL:-}" ]; then
     probe --noproxy '' --proxy "$LOCAL_PROXY_URL" https://chatgpt.com/
   fi
   ```

   `--noproxy '*'` 绕过 curl 使用的代理配置，系统或路由器的隧道仍可能生效，需要另外检查路由。网页 HTTP 响应证明请求到达了服务，首页、登录和模型消息要分别验证。两条路径都异常时，根据 DNS、TCP、TLS 或 HTTP 报错缩小范围，必要时对照 [OpenAI 服务状态](https://status.openai.com/) 和[官方网络说明](https://help.openai.com/en/articles/9247338-network-recommendations-for-chatgpt-errors-on-web-and-apps)。
3. 直连成功而应用失败时，找出发起模型请求的后台进程及其父进程，核对启动入口、代理环境变量和系统代理，并观察发消息时的连接。Windows 可用 `Get-CimInstance Win32_Process` 记录进程号、父进程号和启动时间，用 `Get-NetTCPConnection` 核对 Codex 后台是否连向代理端口。分别核对用户、系统和进程环境，已启动的父进程可能把旧代理传给后来启动的后台进程。Linux 可用 `ss` 查看同类连接，并核对大小写两组变量。Firefox 另查实际配置文件和启动时读取的 `user.js`。记录必要的连接证据，脱敏凭据和敏感地址。
4. 直连失败时，按测试结果排查网络或服务，保留现有可用路径。应用报代理连接失败时，核对失败时刻、代理监听状态和发起请求的进程。已建立的直连与代理连接可能同时存在，尤其要看切换后新建的连接和连接尝试。

### Windows 系统代理已关，桌面端仍访问本地代理

若系统代理已关、进程也没有代理变量，但桌面端仍访问代理，检查应用包内看到的设置。普通终端与打包应用可能读到不同的注册表值。桌面启动日志中的 `ERR_PROXY_CONNECTION_FAILED` 是一条线索。

1. 用 `Get-AppxPackage` 和 `Get-StartApps` 核对实际应用包与入口。对于打包版，在普通 Windows PowerShell 和通过 [Invoke-CommandInDesktopPackage](https://learn.microsoft.com/en-us/powershell/module/appx/invoke-commandindesktoppackage) 启动的包内 Windows PowerShell 中，分别运行同一段只读检查。包内进程将结果写到本次工作目录，使用实际应用的包族名与应用 ID。

   ```powershell
   $settings = Get-ItemProperty -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings'
   $target = [uri]'https://chatgpt.com/'
   $proxy = [Net.WebRequest]::GetSystemWebProxy()
   [pscustomobject]@{
       ManualProxy = $settings.ProxyEnable
       HasAutoConfig = [bool]$settings.AutoConfigURL
       Direct = $proxy.IsBypassed($target)
       Port = $proxy.GetProxy($target).Port
   }
   ```

2. 若仅包内启用了手动代理，核对 `ProxyServer` 与实际故障端口。用户要求直连、已排除策略和自动配置干扰时，先备份包内相关值，再在同一包内将 `ProxyEnable` 设为 DWORD `0`，保留原地址和绕过列表。通过 WinINet 的 `INTERNET_OPTION_SETTINGS_CHANGED` 和 `INTERNET_OPTION_REFRESH` 通知应用刷新。只保留了旧地址且有效路由已直连时，无需删除该地址。
3. 新开一个包内进程复查代理选择，并在真实桌面会话中验证。若旧连接池仍访问代理，分别记录模型消息与受影响插件的结果，用新启动的后台进程复测。包内探针只用于定位配置差异。

## 按用户想要的切换方式修复

- 只需诊断时给出根因和证据。用户要求修复时，备份相关文件，仅修改有证据的设置，保留浏览器绕过代理的规则、应用原有参数和默认协议关联。
- Codex 需要默认直连时，先清除已经确认的持久代理来源。若用户还需要显式代理入口，把代理变量限制在该入口的进程树内。直连入口及其父进程须使用更新后的环境，检查 `HTTP_PROXY`、`HTTPS_PROXY`、`ALL_PROXY`，在区分大小写的系统上也检查小写变体。保留原有启动参数和认证。
- Windows 桌面端刷新后若新请求仍使用旧代理，从应用菜单完全退出，再从开始菜单或用户平时使用的入口打开。关窗口可能只隐藏应用，重开快捷方式也可能复用旧实例。比较重启前后的桌面主进程、后台进程号和启动时间。如果当前修复会话就在该应用中，先验证独立的恢复入口并告知用户重启会中断本轮。需要用户完成退出和重开时，保留桌面验收待办，等用户回到原会话实测。
- Firefox 若应随系统设置切换，优先考虑「使用系统代理设置」。若用户想在代理退出时自动直连，可在独立配置验证 PAC（代理自动配置脚本）的 `PROXY <已确认的本机地址和端口>; DIRECT` 顺序，并在 PAC 中保持原有内网绕过规则。确认用户接受代理不可用时直连的行为，再应用到日常配置。仍有 `user.js` 写死旧值时，同时修正其对应配置。保留标签页和未提交内容，使用浏览器正常重启。

## 验收

- **Codex 桌面端**：使用用户平时的桌面入口和账号，在 Wi-Fi 连接且本机 VPN 或代理关闭后发送一条新消息，确认收到模型回复。核对 VPN 路由以及代理端口，退出 Clash 时确认原端口已停止监听。当前会话需要支持随时关闭 VPN 时，在已打开的桌面会话中关 VPN 后再发一条消息，覆盖实际断线场景。
- **Codex 命令行或 IDE**：通过用户实际使用的相应入口收一条模型回复。浏览器、`curl` 和单独启动的 `codex exec` 只验证各自的访问路径。未在用户的桌面入口完成关 VPN 后的模型往返时，标明桌面端待验证。
- **Firefox**：验证 ChatGPT 和一个普通站点，并核对原有内网绕过规则。采用自动回退时，在同一个隔离会话验证代理可用、不可用、恢复三个阶段。汇报隔离测试与日常浏览器的实测结果。
- 用一句话说明故障原因，再列实际已验证的路径。若新配置尚待应用重启或需要用户登录，明确说明剩余步骤。
