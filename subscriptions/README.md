# 订阅索引（全部自托管于 CxiaoyuN/config）

## 影视脚本源（type=3）

脚本本体在 `scripts/`，订阅 api 指向本仓库 raw 地址，不依赖任何外部仓库。

| 订阅 | 条数 | 地址 |
|---|---|---|
| 全部合并 | 283 | `https://raw.githubusercontent.com/CxiaoyuN/config/main/subscriptions/hoyi-moytv-all.json` |
| 魔蚁Python | 129 | `https://raw.githubusercontent.com/CxiaoyuN/config/main/subscriptions/moytv.json` |
| 魔蚁音频 | 6 | `https://raw.githubusercontent.com/CxiaoyuN/config/main/subscriptions/moytv-audio.json` |
| 火一Python | 137 | `https://raw.githubusercontent.com/CxiaoyuN/config/main/subscriptions/huoyi.json` |
| 火一音频 | 11 | `https://raw.githubusercontent.com/CxiaoyuN/config/main/subscriptions/huoyi-audio.json` |

## 魔蚁插件（idjplugin）

插件本体在 `plugins/zjuhe/`（1159 个），订阅里的 manifest 全部指向本仓库。

| 索引 | 插件数 | 地址 |
|---|---|---|
| Zjuhe | 294 | `https://raw.githubusercontent.com/CxiaoyuN/config/main/subscriptions/zjuhe/self_sub_all.json` |
| Zjuhe | 333 | `https://raw.githubusercontent.com/CxiaoyuN/config/main/subscriptions/zjuhe/self_sub_zjuhe_v4.json` |
| Zjuhe | 246 | `https://raw.githubusercontent.com/CxiaoyuN/config/main/subscriptions/zjuhe/self_subscription.json` |
| Zjuhe | 129 | `https://raw.githubusercontent.com/CxiaoyuN/config/main/subscriptions/zjuhe/self_subscription_latest.json` |

> App「影视 → 订阅 → 添加」直接粘贴地址。

## 魔蚁自建合集（内置订阅）

| 订阅 | 插件数 | 地址 |
|---|---|---|
| 魔蚁镜像（自建） | 389 | `https://raw.githubusercontent.com/CxiaoyuN/config/main/moytv/subscription.json` |
| 魔蚁桌面版（自建） | 279 | `https://raw.githubusercontent.com/CxiaoyuN/config/main/moyi/subscription.json` |
| Z专属 | 401 | `https://raw.githubusercontent.com/CxiaoyuN/config/main/subscriptions/zjuhe/sub_z%E4%B8%93%E5%B1%9E.json` |

插件本体分别托管在 `moytv/plugins/`、`moyi/plugins/`，manifest 为相对路径。

## 首页主题（RFW .rfwtxt）

主题本体在 `rfw_themes/`（10 套，来自「首页DIY」合集），清单见 `rfw_themes/index.json`。

| 主题 | 地址 |
|---|---|
| Emby-动态取色(优化版) | `https://raw.githubusercontent.com/CxiaoyuN/config/main/rfw_themes/Emby-%E5%8A%A8%E6%80%81%E5%8F%96%E8%89%B2(%E4%BC%98%E5%8C%96%E7%89%88).rfwtxt` |
| v223cj_tv | `https://raw.githubusercontent.com/CxiaoyuN/config/main/rfw_themes/v223cj_tv.rfwtxt` |
| 五彩石 | `https://raw.githubusercontent.com/CxiaoyuN/config/main/rfw_themes/%E4%BA%94%E5%BD%A9%E7%9F%B3.rfwtxt` |
| 今日带薪休假-分类兜底主题轮换 | `https://raw.githubusercontent.com/CxiaoyuN/config/main/rfw_themes/%E4%BB%8A%E6%97%A5%E5%B8%A6%E8%96%AA%E4%BC%91%E5%81%87-%E5%88%86%E7%B1%BB%E5%85%9C%E5%BA%95%E4%B8%BB%E9%A2%98%E8%BD%AE%E6%8D%A2.rfwtxt` |
| 柔和天蓝 | `https://raw.githubusercontent.com/CxiaoyuN/config/main/rfw_themes/%E6%9F%94%E5%92%8C%E5%A4%A9%E8%93%9D.rfwtxt` |
| 柔粉藕荷护眼 | `https://raw.githubusercontent.com/CxiaoyuN/config/main/rfw_themes/%E6%9F%94%E7%B2%89%E8%97%95%E8%8D%B7%E6%8A%A4%E7%9C%BC.rfwtxt` |
| 深邃墨绿夜间护眼 | `https://raw.githubusercontent.com/CxiaoyuN/config/main/rfw_themes/%E6%B7%B1%E9%82%83%E5%A2%A8%E7%BB%BF%E5%A4%9C%E9%97%B4%E6%8A%A4%E7%9C%BC.rfwtxt` |
| 渐变暖杏护眼 | `https://raw.githubusercontent.com/CxiaoyuN/config/main/rfw_themes/%E6%B8%90%E5%8F%98%E6%9A%96%E6%9D%8F%E6%8A%A4%E7%9C%BC.rfwtxt` |
| 灰雾青护眼 | `https://raw.githubusercontent.com/CxiaoyuN/config/main/rfw_themes/%E7%81%B0%E9%9B%BE%E9%9D%92%E6%8A%A4%E7%9C%BC.rfwtxt` |
| 羊皮纸暖棕护眼 | `https://raw.githubusercontent.com/CxiaoyuN/config/main/rfw_themes/%E7%BE%8A%E7%9A%AE%E7%BA%B8%E6%9A%96%E6%A3%95%E6%8A%A4%E7%9C%BC.rfwtxt` |

> App 设置 → 主题与外观 / 主页页面 → 首页主题 → 导入主题，选对应 `.rfwtxt` 即可。

## 其他

- `moytv/sources/Taiwan18.m3u`：直播源播放列表（来自 i短剧插件包）。
