---
name: 教学辅助 Agent
description: 每类成果一只彩色文件夹，打开的那只铺满主画面
colors:
  ink: "#1c2130"
  ink-soft: "#535b70"
  ink-hover: "#3a4258"
  line: "#c9cfdd"
  line-soft: "#e3e7ef"
  wash: "#f4f6fa"
  paper: "#ffffff"
  card-exam: "#d8372a"
  card-exam-deep: "#b3261b"
  card-lecture: "#1d5bd8"
  card-lecture-deep: "#174bb5"
  card-lesson-plan: "#6b3fc0"
  card-lesson-plan-deep: "#5a31a8"
  card-key-points: "#f5b700"
  card-key-points-deep: "#7a5600"
  card-reorganize: "#0a7f8c"
  card-reorganize-deep: "#08656f"
  card-qa: "#b8246f"
  card-qa-deep: "#9a1b5b"
  mark: "#ffd23e"
  mark-hover: "#ffbf00"
  mark-soft: "#fff0b0"
  danger: "#a92318"
  danger-wash: "#fde3df"
  danger-ink: "#7d1a14"
  disabled: "#dfe3ec"
  disabled-ink: "#5d6578"
typography:
  display:
    fontFamily: "Noto Sans SC Variable, Noto Sans SC, PingFang SC, Microsoft YaHei UI, sans-serif"
    fontSize: "34px"
    fontWeight: 800
    lineHeight: 1.25
    letterSpacing: "-0.015em"
  headline:
    fontFamily: "Noto Sans SC Variable, Noto Sans SC, PingFang SC, Microsoft YaHei UI, sans-serif"
    fontSize: "22px"
    fontWeight: 800
    lineHeight: 1.45
  title:
    fontFamily: "Noto Sans SC Variable, Noto Sans SC, PingFang SC, Microsoft YaHei UI, sans-serif"
    fontSize: "18px"
    fontWeight: 800
    lineHeight: 1.65
  tab-active:
    fontFamily: "Noto Sans SC Variable, Noto Sans SC, PingFang SC, Microsoft YaHei UI, sans-serif"
    fontSize: "20px"
    fontWeight: 800
    lineHeight: 1.65
  reading:
    fontFamily: "Noto Sans SC Variable, Noto Sans SC, PingFang SC, Microsoft YaHei UI, sans-serif"
    fontSize: "16px"
    fontWeight: 400
    lineHeight: 1.85
  body:
    fontFamily: "Noto Sans SC Variable, Noto Sans SC, PingFang SC, Microsoft YaHei UI, sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.65
  button:
    fontFamily: "Noto Sans SC Variable, Noto Sans SC, PingFang SC, Microsoft YaHei UI, sans-serif"
    fontSize: "15px"
    fontWeight: 700
    lineHeight: 1.65
  label:
    fontFamily: "Noto Sans SC Variable, Noto Sans SC, PingFang SC, Microsoft YaHei UI, sans-serif"
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1.5
  code:
    fontFamily: "Cascadia Code, Consolas, Menlo, Noto Sans SC Variable, monospace"
    fontSize: "0.92em"
rounded:
  mark: "5px"
  control: "8px"
  tab: "9px"
  card: "10px"
  panel: "12px"
  dialog: "14px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "16px"
  lg: "24px"
components:
  button-primary:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
    typography: "{typography.button}"
    rounded: "{rounded.control}"
    padding: "0 18px"
    height: "38px"
  button-primary-hover:
    backgroundColor: "{colors.ink-hover}"
  button-primary-disabled:
    backgroundColor: "{colors.disabled}"
    textColor: "{colors.disabled-ink}"
  button-export:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.card-exam-deep}"
    typography: "{typography.button}"
    rounded: "{rounded.control}"
    padding: "0 15px"
    height: "40px"
  button-plain:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "0 14px"
    height: "38px"
  folder-tab:
    backgroundColor: "{colors.card-exam}"
    textColor: "{colors.paper}"
    typography: "{typography.button}"
    rounded: "{rounded.tab}"
    padding: "0 18px"
    height: "40px"
  folder-tab-active:
    typography: "{typography.tab-active}"
    padding: "0 22px"
    height: "50px"
  citation:
    backgroundColor: "{colors.mark}"
    textColor: "{colors.ink}"
    rounded: "{rounded.mark}"
    padding: "0 5px"
    height: "20px"
  citation-hover:
    backgroundColor: "{colors.mark-hover}"
  citation-active:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.mark}"
  source-open:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.card}"
    padding: "2px 16px 4px"
  composer:
    backgroundColor: "{colors.paper}"
    rounded: "{rounded.panel}"
    padding: "10px 12px 12px"
---

# Design System: 教学辅助 Agent

## Overview

**Creative North Star: "摊开的彩色文件夹"**

每类成果是一只有颜色的文件夹，打开的那只铺满主画面。颜色负责说明"这是哪一类"，白纸负责阅读，黄色编号负责把结论连回教材原文。

界面用于明亮房间里的投屏：大面积纯色、粗标题、黑白分明的正文。需求栏和顶栏保持白底墨字，把画面让给成果。

**Key Characteristics:**

- 整块卡纸色铺满成果区，不是点缀色
- 纯白、直角、无阴影的纸
- 黄色编号对应教材出处
- 墨色主按钮，全站一致
- 只有一套无衬线字体，靠字重和字号分层

## Colors

六种饱和卡纸色，加一套偏蓝的墨色中性色。

### Primary

每种卡纸色配一个深色版本。原色铺底，深色用于白底上的同类文字和图标。

- **试卷红**（#d8372a，深 #b3261b）
- **讲义蓝**（#1d5bd8，深 #174bb5）
- **教案紫**（#6b3fc0，深 #5a31a8）
- **知识点黄**（#f5b700，深 #7a5600）：唯一配墨色字的卡纸，其余配白字
- **重排青**（#0a7f8c，深 #08656f）
- **问答洋红**（#b8246f，深 #9a1b5b）

卡纸色掺白 12%–14% 得到浅底，用于需求气泡、示例按钮、表头和骨架屏。

### Secondary

- **编号黄**（#ffd23e，悬停 #ffbf00）：出处编号，以及白底上的文字选中色。
- **提示浅黄**（#fff0b0）：上传核对时的提示块。

### Neutral

- **墨**（#1c2130）：正文、主按钮、焦点框。
- **浅墨**（#535b70）：白底上的次要说明。
- **线**（#c9cfdd）与**浅线**（#e3e7ef）：控件边框与分隔线。
- **水洗灰**（#f4f6fa）：悬停、代码和引用的底色。
- **纸白**（#ffffff）：页面、纸张和浮层。
- **警示红**（#a92318；浅底 #fde3df 配 #7d1a14）：失败、删除和错误通知，与试卷红区分使用。

### Named Rules

**The 一夹一色 Rule.** 颜色只表示成果类型。同一时刻，标签、文件夹、步骤勾和浅底都跟随当前类型换色；其他五色只出现在标签和历史记录的类型签上。

**The 编号黄 Rule.** 带底色的黄色小编号只表示教材出处，有对应原文时可以点开。知识点黄文件夹里的编号加 1.5px 墨色内描边，与卡纸分开。

## Typography

**Display / Body Font:** Noto Sans SC Variable（随项目提供，离线可用），后备 Noto Sans SC、PingFang SC、Microsoft YaHei UI。

**Label-Mono Font:** Cascadia Code，后备 Consolas、Menlo，只用于代码和命令。

### Hierarchy

- **Display**（800，34px，1.25，-0.015em）：文件夹上的成果标题，最多两行。大屏 40px，窄文件夹 26px。
- **Headline**（800，22px，1.45）：纸内一级标题（1.375em）。左栏引导标题同字号，行高 1.35。
- **Title**（800，18px）：出处栏和弹出面板的标题。
- **Tab Active**（800，20px）：当前标签；其余标签用 Button。
- **Reading**（400，16px，1.85）：纸内正文，行宽上限 50em。投屏时 19px。
- **Body**（400，15px，1.65）：界面默认文字；强调用 500 或 600。
- **Button**（700，15px）：主按钮、导出和标签。
- **Label**（400，13px，1.5）：步骤说明、范围和历史时间。

### Named Rules

**The 三米 Rule.** 窗口宽度不小于 1600px，或在桌面宽度下点"只看成果"时，纸内正文放大到 19px。投屏要看的内容用字重和字号拉开层次，不靠浅灰小字。

## Layout

桌面为两栏：左侧 320px 需求栏，右侧成果区占满其余宽度，上方是 64px 顶栏。页面本身不滚动，需求栏、纸张和出处各自滚动。文件夹内左边是纸，右边是出处栏（27%，限制在 244–440px）。

间距以 4、8、16、24px 为主；文件夹两侧留边 24px，纸内上边距 40px、左右至少 44px。

- **≥1600px**：需求栏 372px，整体字号放大。
- **≤1360px**：需求栏 276px，留边 18px。
- **≤820px**：单栏，底部两个按钮切换"需求"和"成果"，顶栏 56px。
- **文件夹 <800px**：出处栏收起，点编号后打开，正文让位。
- **文件夹 <640px**：出处占满文件夹，标题与导出换行。

"只看成果"隐藏需求栏，让文件夹占满宽度。

## Elevation & Depth

主界面平铺，层次来自色块与白纸的对比。只有浮在页面上方的面板有阴影。

### Shadow Vocabulary

- **弹出面板**（`box-shadow: 0 12px 32px rgb(28 33 48 / .18)`）：教材和历史记录。
- **对话框**（`box-shadow: 0 20px 60px rgb(28 33 48 / .35)`）：上传后核对章节，背后遮罩为 `rgb(28 33 48 / .6)`。

### Named Rules

**The 平纸 Rule.** 白纸、标签和文件夹没有阴影。

## Shapes

纸是直角，控件是圆角。标签只圆上面两角（9px），下边与文件夹连成一片。按钮和输入框 8px，浅底块和展开的出处 10px，输入区和弹出面板 12px，对话框 14px，编号 5px。

控件边框 1.5px，分隔线 1px。图标为 24 网格的描边线条，粗 2px，圆头，显示为 18px。

## Components

### Buttons

- **主按钮**：墨底白字，8px 圆角，高 38px。悬停 #3a4258，按下纯黑，禁用时 #dfe3ec 底配 #5d6578 字。用于发送、保存和空状态的第一步。
- **导出**：白底，字用当前卡纸的深色，高 40px。悬停时底色掺 14% 卡纸色。
- **卡纸描边按钮**：透明底、1.5px 半透明边，字色随卡纸。悬停时叠一层半透明底。
- **白底描边按钮**：白底，1.5px 线色边，悬停时边框变墨色。
- **删除**：先是图标，点一次变成警示红底的确认字样，3 秒后复原。
- **焦点**：2.5px 实线外框，偏移 2px；白底上用墨色，卡纸上用卡纸的字色。

### Folder Tabs（标志组件）

六枚彩色标签常驻，未选中高 40px，悬停 45px，选中 50px 并放大字号。已有成果时带份数圆标。支持左右方向键切换。切换后文件夹换色，纸张从标签下方抽出（450ms）。

### Citations（标志组件）

正文编号与出处栏编号同款：黄底墨字，5px 圆角。点击正文编号后，编号反成墨底黄字，出处栏对应条目展开为白卡，显示完整原文。未展开的条目保留三行。

### Paper

白底直角，最小高度占满可视区。表头用卡纸浅底加 2px 卡纸色下边线，行间用 1px 线。宽表格在自己的框内横向滚动。

### Inputs

- **输入区**：1.5px 边框，12px 圆角，聚焦时边框变墨色。
- **下拉框**：水洗灰底，无可见边框，悬停时出现边框。
- **文本框**：1.5px 边框，8px 圆角，高 38px。

### Steps

已完成用卡纸深色的勾，进行中用同色转圈，说明文字用 Label。

### Empty State

没有成果时，纸上写明这类成果包含哪些部分，并给出一个墨色主按钮。

## Do's and Don'ts

### Do:

- **Do** 为新的成果类型在 `[data-skill]` 上定义 `--c` 和 `--deep`；浅色卡纸再改 `--on`、`--rule`、`--lift`。
- **Do** 让正文对比度不低于 4.5:1；白底上的彩色文字用深色版本，不用卡纸原色。
- **Do** 在投屏尺寸下检查标题、正文和编号是否清楚。
- **Do** 让动效使用 `cubic-bezier(.16, 1, .3, 1)`，并在系统要求减少动效时关闭。

### Don't:

- **Don't** 把文件夹缩成灰白三栏里的一条色边。
- **Don't** 给白纸加阴影或圆角。
- **Don't** 把黄色编号样式用在与出处无关的徽标上。
- **Don't** 用卡纸色做主按钮；主按钮始终是墨色 #1c2130。
- **Don't** 引入联网字体或图标库；字体随项目提供，图标写在页面里。
