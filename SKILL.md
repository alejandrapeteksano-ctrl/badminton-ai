---
name: cut-badminton
description: 剪辑羽毛球 MOV、MP4 录像，识别完整回合，去掉捡球和等待，挑选精彩多拍，导出方形原声集锦。用于羽毛球试剪、批量剪辑或已有 Good-Badminton 回合时间的再剪辑。
---

# 羽毛球回合剪辑

以本文件所在目录为技能根目录。下文用 CUT 代表脚本 scripts/cut.py 的绝对路径，用 VIDEO 代表源视频绝对路径，命令中为路径加引号。所有步骤在本地进行。保留原片，避免重复处理试剪、集锦及输出文件夹。

## 换电脑

复制整个 cut-badminton 目录。可让 Codex 直接读取本文件执行。先找 Python 3.9+（Windows 也可用 py -3）、FFmpeg 和 FFprobe。运行 python CUT 自检。需要带 libx264 和 AAC 的 FFmpeg。工具可位于 PATH、技能内的 bin 目录或用 FFMPEG 和 FFPROBE 环境变量指定。缺少依赖时优先使用本机已有工具或平台可信安装源。脚本只用 Python 标准库。不要修改系统目录权限。

## 选段

1. 优先按用户指定范围处理。只说试剪时选最短原片，挑约四个完整回合。批量任务逐片处理，为各片建立独立输出目录。运行 python CUT VIDEO 确认时长、显示方向和音轨。
2. 已有 Good-Badminton 的 rally_segments.json 时先检查与原片对应，确认每段有 start_sec 和 end_sec。否则运行 python CUT VIDEO --sheet 0 --step 2 --out OUT，每张图从左到右、从上到下排 30 帧，近似时间为起点加序号乘间隔，序号从零开始。下一张起点加 60 秒。长间隔只供粗选，剪全场时按 0.5 到 1 秒间隔覆盖全片并检查短回合。候选边界用 --step 0.25 复查。不可照搬其他视频的时间。
3. 观察发球准备、连续攻防、最后落点和双方停步。优先留多拍、杀球救球和前后场转换。略过捡球、走动和停顿。用户指定拍数时逐拍核对，无法确认就说明。不要让用户手抄时间码。
4. 按时间顺序在 OUT 中写入选段 JSON。例如下方为格式示意，数值须依当前素材重选。padding 为前后缓冲秒数，相交区间会合并。默认值见 config.json。square 为 true 时按短边裁方形，anchor 为长边剩余空间中裁切起点的比例，0 靠上或左，1 靠下或右。根据球场位置调整，球员、球网或高球会出框时优先保留原比例。

~~~json
{"padding":1,"square":true,"anchor":0.481,"rallies":[{"start_sec":12.2,"end_sec":22.6},{"start_sec":36,"end_sec":47.5}]}
~~~

## 导出

运行 python CUT VIDEO --rallies JSON路径 --out OUT。输出同名后缀 -highlights.mp4 和记录实际切点的 JSON。重复运行改用新目录。保留现场原声，无配乐和转场。检查脚本完成校验，再抽查开头、结尾和每处接缝。若发现断拍或出框，修正后重新导出。报告选段依据、回合数、成片时长、尺寸、音频和文件位置。区分 Codex 看图选段与外部模型检测。
