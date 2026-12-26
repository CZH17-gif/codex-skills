# Codex Skills / Codex 技能

一组可按需安装的 Codex 技能。

A collection of Codex skills you can install individually.

| Skill / 技能 | 中文 | English |
| --- | --- | --- |
| [android-emulator-ubuntu](android-emulator-ubuntu/SKILL.md) | 在 Ubuntu 上安装和排查 Google 安卓模拟器，并验证应用能否运行。 | Set up and troubleshoot the Google Android Emulator on Ubuntu and verify that an app runs. |
| [cnki-ieee-search](cnki-ieee-search/SKILL.md) | 检索知网和 IEEE Xplore，并通过已授权的访问渠道取得可用全文。 | Search CNKI and IEEE Xplore and retrieve full text through authorized access. |
| [codex-network-repair](codex-network-repair/SKILL.md) | 排查 Codex 或 ChatGPT 只在 VPN 或代理开启时可用的问题，并验证直连与代理切换。 | Diagnose why Codex or ChatGPT depends on a VPN or proxy and verify both connection paths. |
| [czh-figure](czh-figure/SKILL.md) | 用浅色分区和黑色短标签绘制可编辑的论文架构图，附[绘图提示词](czh-figure/references/prompt.md)和[中英文 PPT 样图](czh-figure/assets/style-reference.pptx)。 | Create editable research diagrams with pastel sections and short black labels. Includes a reusable prompt and a bilingual PowerPoint example. |
| [expense-reimbursement](expense-reimbursement/SKILL.md) | 核对多页收据与外币金额，在浏览器填写并复查报销草稿，支持可选的 Linux 窗口记录和 DSP 打印。 | Check multi-page receipts and foreign currency amounts, prepare and verify expense drafts in a browser, and optionally record a Linux window or print via DSP. |
| [uu-display-switch](uu-display-switch/SKILL.md) | 修复 UU 远程显示器标签已切换、画面仍留在原屏的问题，验证双向切换和重连。 | Diagnose stale monitor tabs in UU Remote and verify switching in both directions after reconnecting. |
| [zotero-bilingual-reader](zotero-bilingual-reader/SKILL.md) | 在桌面 Zotero 里排查划词翻译、配置逐页译文和中英目录。 | Troubleshoot selection translation and configure page translations and a bilingual outline in desktop Zotero. |

## 安装与调用 / Install and invoke

克隆仓库，将需要的技能目录复制到 Codex 的个人技能目录。下面以网络排查技能为例。

Clone the repository and copy the desired skill into your personal Codex skills directory. This example installs the network troubleshooting skill.

```bash
git clone https://github.com/CZH17-gif/codex-skills.git
mkdir -p ~/.agents/skills
cp -R codex-skills/codex-network-repair ~/.agents/skills/
```

在 Codex 中输入「用 `$codex-network-repair` 检查为什么我关掉 Clash 后连不上」。

In Codex, enter “Use `$codex-network-repair` to check why I lose access after closing Clash.”

## 许可 / License

[MIT License](LICENSE)
