# Anniversary Calendar 纪念日与生日日历

一个面向 Home Assistant 的纯纪念日与生日传感器，支持公历/农历纪念日、生日年龄、精确计时、最近事件汇总和提前提醒通知脚本，并可配合前端卡片展示。

## 快速接入

### 1. 安装集成

推荐使用 HACS：

1. 在 HACS 中添加自定义仓库：`https://github.com/anonysoul/anniversary_calendar`
2. 搜索并安装 `纪念日与生日日历`
3. 重启 Home Assistant

也可以手动安装：

1. 将 `custom_components/anniversary_calendar` 目录复制到 HA 配置目录下的 `custom_components/`
2. 重启 Home Assistant

### 2. 在 HA 中添加并配置

支持集成配置流，推荐直接在 UI 中完成配置：

1. 打开 `设置 > 设备与服务 > 添加集成`
2. 搜索 `纪念日与生日日历`
3. 按 3 步填写：
   - 基本设置：名称、通知脚本、通知时间、是否暴露详细属性
   - 纪念日设置：公历纪念日、农历纪念日、精确计时纪念日
   - 通知规则：通知规则

默认会创建实体 `sensor.anniversary_calendar`。如果你是旧版 YAML 用户，实体名仍取决于 `name`。

UI 中显示的是中文字段名，底层仍然对应原来的 YAML 键：

| UI 中的名称 | 对应旧 YAML 键 |
| --- | --- |
| 公历纪念日 | `solar_anniversary` |
| 农历纪念日 | `lunar_anniversary` |
| 精确计时纪念日 | `calculate_age` |
| 通知规则 | `notify_principles` |

也就是说，UI 里看不到 `solar_anniversary`、`lunar_anniversary`、`calculate_age`、`notify_principles` 这些英文键名，但它们仍然是这几个字段实际对应的数据结构。

### 3. 接入前端卡片

推荐先完成后端集成，再将前端卡片 `anniversary-calendar-card` 绑定到实体：

1. 将前端卡片 `anniversary-calendar-card.js` 放入 `/config/www/community/anniversary_calendar_card/`
2. 在 Lovelace 资源中添加：

```yaml
resources:
  - type: module
    url: /local/community/anniversary_calendar_card/anniversary-calendar-card.js
```

3. 添加卡片：

```yaml
type: custom:anniversary-calendar-card
entity: sensor.anniversary_calendar
```

如果你沿用旧版 YAML 配置，例如 `name: holiday`，这里的实体改成你的实际实体 ID，比如 `sensor.holiday`。

## 支持的能力

- 阳历/农历纪念日与生日全量倒计时（自动跨年滚动、含当天提示）
- 生日自动计算年龄，纪念日自动计算周年（`data.next_event` 概览徽章中精简不显示“周年”）
- `data.next_event` 统一汇总所有生日与精确计时纪念日中最近的一个事件
- `calculate_age` 精确到秒的纪念日计时
- `notify_principles` + `notify_script_name` 纪念日/生日提前提醒
- 纯本地计算，零外部接口依赖与零磁盘缓存
- UI 配置流（含输入格式校验），同时保留 YAML 向后兼容

## 项目结构

- `custom_components/anniversary_calendar/lunar.py`：无状态公历/农历转换模块
- `custom_components/anniversary_calendar/anniversary.py`：纯业务计算引擎（生日/纪念日排序、精确计时、提醒匹配）
- `custom_components/anniversary_calendar/sensor.py`：纯异步 Home Assistant `SensorEntity` 适配层
- `custom_components/anniversary_calendar/config_flow.py`：UI 配置流与选项流（含输入校验）
- `tests/`：单元测试（运行 `python3 -m unittest discover -s tests -v`）

## 配置示例

### UI 字段与旧键名对照

| UI 中的名称 | 旧 YAML 键 | 说明 |
| --- | --- | --- |
| 公历纪念日 | `solar_anniversary` | `MMDD` 或 `YYYYMMDD` -> 名称列表 |
| 农历纪念日 | `lunar_anniversary` | `MMDD` 或 `YYYYMMDD` -> 名称列表 |
| 精确计时纪念日 | `calculate_age` | 列表，每项包含 `date` 和 `name` |
| 通知规则 | `notify_principles` | 键是提前天数，值是公历/农历日期列表 |

### UI 配置里的对象格式

UI 中的“公历纪念日”对应 `solar_anniversary`：

```yaml
0101:
  - 元旦聚餐
20200220:
  - bb生日
  - aa和bb结婚纪念日
```

说明：

- 文案包含“生日”且提供 8 位出生日期（`YYYYMMDD`）时，会显示成 `xx生日 1岁`
- 其它提供 8 位日期的纪念日在详情/弹窗中显示为 `xx纪念日 1周年`，概览徽章 `data.next_event` 中不显示“周年”后缀

UI 中的“农历纪念日”对应 `lunar_anniversary`：

```yaml
0321:
  - 妈妈农历生日
```

UI 中的“精确计时纪念日”对应 `calculate_age`：

```yaml
- date: "2022-10-10 10:23:10"
  name: aa和bb结婚周年
```

UI 中的“通知规则”对应 `notify_principles`：

```yaml
'14|7|1|0':
  - date: "0101"
    solar: true
  - date: "0102"
    solar: false
```

### 旧版 YAML 配置

仍然支持 `configuration.yaml`：

```yaml
sensor:
  - platform: anniversary_calendar
    name: anniversary_calendar
    solar_anniversary:
      "0121":
        - aa生日
        - cc生日
      "20200220":
        - bb生日
        - aa和bb结婚纪念日
    lunar_anniversary:
      "0321":
        - aa农历生日
    calculate_age:
      - date: "2022-10-10 10:23:10"
        name: "aa和bb结婚周年"
    notify_script_name: "test"
    notify_times:
      - "09:10:00"
      - "13:00:00"
    notify_principles:
      "14|7|1|0":
        - date: "0101"
          solar: false
        - date: "0102"
```

## 通知脚本示例

```yaml
test:
  sequence:
    - service: notify.mobile_app_xxx
      data:
        title: "纪念日提醒"
        message: "{{ message }}"
```

回调里的 `message` 会是已经拼好的提醒文案，例如“距离 xx 生日还有 7 天”。

## 版本说明

- `1.0.0`：首个正式版本，提供纯纪念日与生日日历集成 `anniversary_calendar`，支持公历/农历全量倒计时、生日年龄计算、`data.next_event` 最近事件汇总、精确计时、提前提醒通知及 UI 配置流
