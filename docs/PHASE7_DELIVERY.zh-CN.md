# Phase 7：交付（Verified）

## 交付目标

Phase 7 不增加 Agent，而是确保陌生开发者能从 GitHub 理解、启动、验证和演示项目，并且不会因
默认命令意外调用付费模型。

## 已验证交付物

- `README.md`：定位、边界、Docker Quick Start、正式评估结果和仓库导航；
- `Dockerfile`：Python 3.13 非 root API 镜像，包含测试和冻结评估证据；
- `compose.yaml`：PostgreSQL 18、API、健康检查和项目专属命名 volume；
- `scripts/docker-init-database.sh`：空 volume 首次启动时顺序执行 15 个迁移及全部代表性 Seed；
- `scripts/setup_checkpoint.py`：初始化隔离的 LangGraph PostgreSQL Checkpoint 表；
- `scripts/demo_smoke.py`：验证 readiness、机会排序和发布风险阻断；
- `Makefile`：启动、Smoke、测试、Lint、日志、停止与明确的重建命令；
- `.github/workflows/ci.yml`：PostgreSQL 18 干净服务、迁移、Seed、Checkpoint、Lint 和测试；
- `docs/ARCHITECTURE.md`：运行链路、数据库信任边界、可靠性约束和 Reviewer 取舍；
- `docs/DEMO_GUIDE.zh-CN.md`：8–10 分钟面试 Demo 与故障预案；
- `docs/INTERVIEW_QA.zh-CN.md`：核心 Agent/RAG/状态/评估/生产边界问答。

## 本地验收证据

1. 从不存在的 `productpulse_multi_agent_postgres` volume 启动 PostgreSQL 18；
2. 15 个迁移、PP-G-001—020、PP-O-001—003、PP-L-001—003 Seed 全部成功；
3. PostgreSQL 和 FastAPI 均达到 Docker healthy；
4. Demo Smoke 正确输出：批量导出为机会首选且需要审批，支付 SDK 发布为 blocked 且不进入审批；
5. 容器内全量测试 `190 passed`；
6. 默认 API 容器不注入 `OPENAI_API_KEY`，不会因 Demo 产生模型费用。

## 交付中发现并修复的问题

- PP-ISSUE-018：PostgreSQL 18 volume 应挂载 `/var/lib/postgresql`；
- PP-ISSUE-019：入口初始化阶段应使用 Unix socket，而不是 TCP；
- PP-ISSUE-020：healthcheck 必须检查 TCP，避免临时初始化服务过早报告健康；
- PP-ISSUE-021：Docker 镜像必须包含冻结评估产物，才能复现盲审测试。

## 未声称完成的能力

- 云环境公开部署；
- 真实企业身份与权限系统接入；
- 真实生产数据、SLA、容量与业务收益验证；
- 自动异常检测和真实高风险动作执行。

这些能力是后续产品化方向，不影响本 Portfolio Project 的本地可复现交付门禁。
