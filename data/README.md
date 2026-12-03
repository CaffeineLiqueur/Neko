# data/

本目录存放**本地运行数据**，不入版本库（`.gitignore` 里 `data/*` + `!data/README.md`）。

| 文件 | 内容 |
| --- | --- |
| `mood_state.json` | 宠物心情 / 饱食 / 精力与互动计数 |
| `weather_cache.json` | 天气缓存 |
| `chat_history/` | 对话记录：`index.json` 会话索引、`conv_<id>.json` 消息、`memory.json` 长期记忆（称呼/喜好/习惯） |

删除后程序会按默认值重建，但聊天记录不可恢复，迁移机器时记得手动拷贝。