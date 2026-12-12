已完成第 1、2、3 项，所有改动保留在工作树中。

- [中文实施报告](docs/research/04_astra_items123/REPORT.md)
- [跨 profile 配对分析图](results/cross_profile/contrasts.png)
- [验证与敏感性分析](results/validation_sensitivity.md)
- [本地发布包，88 MB](_release/repo.tar.zst)

**验证全部通过。** 80 项测试通过，工作区与解压后的发布包分别运行 `make reproduce`，均有 64 份结果逐字节一致。

三个模型的跨 profile 交互差分别为 −60.5、−39.5、−37.0 个百分点。原人审 κ 仍为 0.655，未达到预设门槛，所有原始假设判定保持不变。

新增 API 费用为 **$0**。未修改原始数据，未触碰第 6 项，未提交或上传。许可证尚待你决定，跨平台复现尚未验证。