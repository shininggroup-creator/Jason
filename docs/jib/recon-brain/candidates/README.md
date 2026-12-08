# 候选验证区（未经认证）

本目录下的候选卡（C-*.md），以及 `config/recon_source_map.json`、`config/recon_domain_checklists.json`，全部是**未经认证的候选材料**：

- 不是正式技能，不写入得到大脑的正式知识库。
- **不得自动部署**：`activation` 等调度代码不读取本目录；两份配置的 `auto_deploy` 都是 `false`，由测试 `tests/jib/test_recon_candidates.py` 强制检查。
- 只有在人工调用 `cli req / sources / check / ach / judge / update / depth`、`gaps`、`voi` 时才会用到它们，作为提示。
- 升级条件：原始来源核实完成；开放题实测有正向结果；Jason 批准。只出自模型训练知识的内容不得升级。
