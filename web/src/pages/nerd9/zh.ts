import type { N9 } from "../nerd9.i18n";
/** Menu label (EN "Legal stuff", DE "Legal stuff") */
export const nav = "Legal stuff";
/** One-line landing link text (EN "Legal stuff: two Garmin licences, what goes into the network and what never does") */
export const land = "Legal stuff：两份 Garmin 许可，哪些数据进入网络，哪些永远不会";
const t: N9 = {
  back: "← 第8部分：无中心的信任",
  h1: "第9部分：Legal stuff",
  subtitle: "两份 Garmin 许可，两套规则——哪些可以进入网络，哪些永远不会，以及为什么有一个切换开关",
  intro:
    "Garmin 手表通过两条途径到达 pumpfoil.org。一条是我们自己的 **Connect IQ 应用**在手表上记录，并通过手机直接上传给我们。另一条是骑手关联 **Garmin Connect**，由 Garmin 把同一次滑行的活动文件发给我们。技术上这是同一次滑行——法律上却是两条不同的途径，各自适用一份 Garmin 许可。从第7部分起，一次滑行的结果可以传到网络中的其他服务器。本部分说明这对 Garmin 数据意味着什么。",
  wege: {
    h: "两条途径，两份许可",
    p: "两份许可都要求隐私政策、用户同意以及应要求删除。区别在于它们对数据转交的规定。",
    ciq: {
      titel: "由我们的 Connect IQ 应用记录", tag: "参与", vertrag: "Connect IQ License Agreement, Exhibit A",
      li: [
        "隐私政策须说明我们收集、保存和**转交**哪些数据（第 I.a 节）。",
        "位置信息仅在用户主动开启后使用（I.c）；数据仅在骑手**明确事先同意**后使用，且仅用于该目的（I.d）。",
        "撤回同意或提出删除请求后，不保留任何数据（I.d ii）。",
      ],
    },
    gc: {
      titel: "由 Garmin Connect 提供", tag: "暂缓", vertrag: "Garmin Connect Developer Program Agreement, Rev H",
      li: [
        "来自 API 的数据只能**在我们自己的应用中**格式化、显示和使用（4.1）。",
        "未经 Garmin 书面批准，不得提供将数据转交给**第三方平台**的接口（5.2 o）——其他运营者的服务器就属于这类平台。",
        "无论数据在哪里显示或转交，都要保留可见的来源：**Garmin [设备型号]**（6.4）。",
      ],
    },
    frage:
      "Connect IQ 许可中有一句话存在解释空间：它禁止出售、出租或转让我们**从 Garmin 收到**的、关于用户活动的数据（I.d iii）。我们的理解是，这指的是 Garmin 提供的数据——而不是我们自己的应用在手表上记录的数据，同一份许可把后者称为提交给我们而非提交给 Garmin 的数据。我们正在请 Garmin 确认这一点。",
  },
  daten: {
    h: "哪些进入网络——哪些永远不会",
    p: "按每次记录，并且只在骑手同意后（第7部分）。在第1级或第2级，加速度数据和原始记录永远不会离开主服务器。",
    zeilen: [
      { stufe: "第1级", wer: "所有合作服务器", was: "显示名称、国家、头像 · 开始时间（或只到整点） · 运动类型、装备、获准时的地点名称、设备 · 我们自己分析得出的数字：滑行次数、在水翼上的距离和时间、最高速度、最佳滑行、泵动次数、飞行冲刺 · 一张不含地图、坐标和时间的滑行形状图" },
      { stufe: "第2级", wer: "骑手选择的服务器", was: "逐条滑行 · 抽稀到最多 600 个位置的轨迹（每次滑行最多 400 个，含速度），地点隐藏时会被平移到远处 · 逐点心率仅在单独许可后提供" },
      { stufe: "永不", wer: "", was: "加速度计及其他原始传感器数据 · 原始 FIT 文件 · 全分辨率 GPS 记录 · 任何用于广告、数据买卖或 AI 训练的用途" },
    ],
    p2: "字段的完整清单以及强制执行它的代码都是公开的：[docs/federation](https://github.com/kechel/pumpfoil/tree/main/docs/federation)。",
  },
  bis: {
    h: "在 Garmin 作出决定之前",
    li: [
      "来自 **Garmin Connect** 的活动留在 pumpfoil.org（以及我们自己的备用服务器上，同一运营者）。它们不会发往其他运营者的服务器。",
      "如果**我们自己的应用**也记录了同一次滑行，网络得到的是那份记录的结果——与 Garmin 版本并行计算并保持更新。",
      "pumpfoil.org 上的**本地排行榜和纪录**仍像以前一样使用更好的那份记录。",
      "**全网 Performance Board** 和**全球赛事**只使用允许共享的版本——因此每台服务器显示的数字都相同。",
      "**你自己上传的 FIT 文件**是你自己的文件：它们和其他任何记录一样参与。",
    ],
  },
  umschalter: {
    h: "记录详情中的切换开关",
    p: "如果一次滑行同时存在两个版本且两者不同，记录页面会显示 **数据来源：Garmin Connect / Pumpfoil 应用**。在这里采用更好的记录；网络采用应用的记录。开关可以同时展示两者，这样就没人会奇怪为什么别处的数字略有不同。",
    beispiel: "2026 年 12 月的例子：Garmin 文件 14 次滑行，应用记录 13 次滑行——同一次滑行，同一位骑手。",
  },
  garmin: {
    h: "我们向 Garmin 提出的请求",
    p: "我们正以书面形式向 Garmin 请求两件事：批准在骑手同意、注明来源并在全网删除的前提下，把 Garmin Connect 的活动纳入交换——并确认我们自己应用的记录在获得同意后可以由我们共享。答复一到，服务器上的一个开关就能改变规则；无需更新应用。",
  },
  hinweis: "这不是法律意见——这是我们对合同的理解。每一条款都附节号引用在 [GARMIN-REGELN.md](https://github.com/kechel/pumpfoil/blob/main/docs/federation/GARMIN-REGELN.md) 中。",
  bild: {
    uhr: "Garmin 手表", app: "Pumpfoil 应用", appUnter: "Connect IQ · 直接上传", gc: "Garmin Connect",
    gcUnter: "来自 Garmin 的活动文件", server: "pumpfoil.org", netz: "网络", teilt: "经同意后共享",
    bleibt: "保留，直到 Garmin 作出决定", eigene: "如果应用也记录了：用那个版本",
    cap: "同一次滑行可以通过两条途径到达 pumpfoil.org。我们 Connect IQ 应用的记录在骑手同意后参与网络。来自 Garmin Connect 的活动留在 pumpfoil.org，直到 Garmin 作出决定——如果我们的应用记录了同一次滑行，网络得到的则是那个版本。",
  },
};
export default t;
