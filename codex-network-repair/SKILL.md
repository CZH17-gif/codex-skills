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
3. 直连成功而应用失败时，确认失败的实际进程及其父进程。Linux 可用 `ss` 查看代理监听及该进程的已建立连接，再核对启动入口、大小写两组代理环境变量和系统代理。Codex 的联网请求可能来自后台子进程。Firefox 要核对当前使用的配置、网络设置和每次启动读取的 `user.js`。只记录代理模式、监听状态和必要报错，遇到凭据或敏感地址时脱敏。
4. 直连失败时，按测试结果排查网络或服务，保留现有可用路径。已退出的代理端口报连接拒绝，且故障进程确实指向该端口时，再修复应用的代理依赖。

## 按用户想要的切换方式修复

- 只需诊断时给出根因和证据。用户要求修复时，备份相关文件，仅修改有证据的设置，保留浏览器绕过代理的规则、应用原有参数和默认协议关联。
- Codex 若需两个入口，可在现有用户级启动配置保留一个直连入口和一个显式代理入口。直连入口清除它及后台子进程会继承的 `HTTP_PROXY`、`HTTPS_PROXY`、`ALL_PROXY` 大小写变量，保留其余启动参数和认证。确认应用支持的退出方式，先完全退出旧进程再从所选入口打开。关窗可能只隐藏常驻应用，重开快捷方式也可能复用同一个实例。重启会中断当前会话时，先确保有独立、可验证的恢复入口。
- Firefox 若应随系统设置切换，优先考虑「使用系统代理设置」。若用户想在代理退出时自动直连，可在独立配置验证 PAC（代理自动配置脚本）的 `PROXY <已确认的本机地址和端口>; DIRECT` 顺序，并在 PAC 中保持原有内网绕过规则。确认用户接受代理不可用时直连的行为，再应用到日常配置。仍有 `user.js` 写死旧值时，同时修正其对应配置。保留标签页和未提交内容，使用浏览器正常重启。
- 复查进程是否已更换并加载新配置。改动文件之后只看文件内容，无法判断常驻实例用的是哪条路径。

## 验收

- **Codex**：通过每个需要支持的入口验证现有账号能收到模型回复，并复查实际后台连接。若只能测试命令行，说明桌面端验证到哪一层。只有确认代理未监听或有等效隔离证据时，才宣称通过了代理退出场景。
- **Firefox**：验证 ChatGPT 和一个普通站点，并核对原有内网绕过规则。采用自动回退时，在同一个隔离会话验证代理可用、不可用、恢复三个阶段。汇报隔离测试与日常浏览器的实测结果。
- 用一句话说明故障原因，再列实际已验证的路径。若新配置尚待应用重启或需要用户登录，明确说明剩余步骤。
