# Codex Hyper-Harness v2 · 分层多代理编排引擎

[English](README.md) · [简体中文](README.zh-CN.md)

**一套零冗余开销的分层多代理编排框架：包含零 Token 确定性监工、执行完整性守卫、防队头阻塞优先级构建队列与 SQLite 任务看板。**

---

## 解决的核心系统性痛点

在科研实验、算法工程或自动化构建场景中并行调度 10+ 自主代理线程时，默认单兵配置常见 6 类系统性失效模式：
1. **静默禁用委派**：全局配置中残留的相互冲突指令导致子代理并行被隐式关闭；
2. **冗长零产出空转**：缺少精简契约时模型在空轮次输出大段报告，白白消耗上下文与配额；
3. **过期任务陷阱**：缺少新鲜度过滤导致高阶推理模型反复检查已失效任务；
4. **元任务偏航**：工作线程未加作用域隔离时容易偏离真正交付物去修改/测试自身 Hook；
5. **构建队列队头阻塞**：粗粒度 CPU/RAM 门槛在多核空闲时阻死后续构建任务；
6. **阻塞式干等人类操作**：缺少 `needs_human` 隔离通道而占用并发工作槽。

## 四层模型调度与核心组件

| 层级 | 配置角色 | 推理档位 | 核心职责 |
|---|---|---|---|
| **Tier 0** | Python 确定性守护 | 零 LLM Token | 队列调度、状态同步、停滞检查、HTTP 看板与日志解析 |
| **Tier 3 Micro / Scout** | 轻量侦察与脚手架 | `low` | 结构化提取、影响面检索、候选筛选与机械改动 |
| **Tier 2 Builder** | 均衡构建工程师 | `medium` | 求解器编写、缺陷修复、单元测试与交付打包 |
| **Tier 1 Architect** | 深度架构审计官 | `high` | 核心算法攻关、形式化验证与独立终审门禁 |

- **Priority Build Queue & Core Affinity**：支持核心亲和与优先级插队的编译/评测队列；
- **Anti-Tamper Integrity Guard (`harness/integrity_guard.py`)**：对宪法文件、Hook 与配置参数进行 SHA-256 防篡改守护；
- **One-Shot Submission Gate (`harness/submission_gate.py`)**：严格要求独立终审通过（`readiness_score >= 85`）方可执行关键提交。

## 快速上手

```bash
cp profiles/*.config.toml ~/.codex/
python harness/mission_board.py seed-backlog
python harness/board_server.py --port 8765
python harness/supervisor.py pulse --auto-refill --kick-builds
python -m unittest discover -s tests -v
```

完整架构解析请见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)，开源协议为 [MIT License](LICENSE)。
