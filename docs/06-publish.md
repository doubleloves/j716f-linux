# 上传到 GitHub 新仓库

本地仓库已经初始化在 `github/j716f-linux`（分支 `main`），可以直接
push。

## 1. 快速检查

```bash
cd github/j716f-linux
git status --short        # 应为空
git log --oneline -3
git ls-files | wc -l
```

## 2. 建远端

在 GitHub 网站 New repository，命名建议 `j716f-linux`（或任意名字），
**不要**勾选 “Add a README / .gitignore / license”（避免初始冲突）。

```bash
git remote add origin git@github.com:<你的用户名>/j716f-linux.git
git push -u origin main
```

若使用 HTTPS：

```bash
git remote add origin https://github.com/<你的用户名>/j716f-linux.git
```

## 3. 发布前请自检

1. **不要上传**：boot img、firmware、原厂 XML、SSH 私有密钥。
   `.gitignore` 已排除常见镜像与 `*qdcm_calib_data*.xml`。
2. **许可证**：`LICENSE` 是 MIT（本项目自己写的脚本/文档）；
   `kernel/patches/` 的内核补丁是 GPL-2.0-only。在 GitHub 仓库页面
   “License” 里选 MIT 即可，内核补丁的 GPL 由文件头/README 说明。
3. **版权**：原厂 QDCM 的派生 CSV（`display-calibration/data/`）来自
   Qualcomm/厂商数据，仓库说明里已标注。如果担心再分发问题，可以删掉
   `data/*.csv`，只留解析脚本。
4. **个人信息**：`archive/notes/` 已自动脱敏；提交前可以再跑一次
   搜索（见下）。
5. **图片**：仓库没有截图。如果以后要加，先确认截图里没有你的 Wi‑Fi、
   账号、通知内容。

自检（PowerShell 风格，Unix 下用 `grep -R`）：

```bash
grep -RInE '\b(10|192\.168|172\.(1[6-9]|2\d|3[01]))\.[0-9]+\.[0-9]+\.[0-9]+\b' . --exclude-dir=.git
grep -RInE '([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}' . --exclude-dir=.git
grep -RInE 'BEGIN (RSA|OPENSSH|PRIVATE)|api[_-]?key|client_secret|access_token' . --exclude-dir=.git
```

## 4. 可选：GitHub 发布说明（Release）

推送后建议建一个 tag，例如 `v0.1.0`，Release 里说明：

- 基线内核 `6.15.11-j716f #106`、Ubuntu 26.04.1；
- 已验证的功能与已知问题（见 `docs/03-validation.md`、`04-known-issues.md`）；
- 不包含镜像；如何用 `kernel/patches` 重建；
- 屏幕校准为负结果，不承诺显示效果改善。

```bash
git tag v0.1.0
git push origin v0.1.0
```

## 5. 仓库描述建议

> Mainline Linux 6.15.11 Ubuntu 26.04 bring-up for Lenovo TB-J716F (SM8250):
> kernel patches, board DTS changes, system services, notes, and a negative
> display-calibration study.

Topics 建议：`lenovo-j716f`, `snapdragon-870`, `sm8250`, `linux-mainline`,
`ubuntu`, `android-tablet`, `drm-msm`, `gdsc`。
