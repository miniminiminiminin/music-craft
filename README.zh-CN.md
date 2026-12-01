<p align="center"><img src="assets/mascot.png" width="220" alt="music-craft 吉祥物"></p>

# music-craft

[English](README.md) · [한국어](README.ko.md) · **简体中文**

一个从零开始创作音乐的智能体技能：写出乐谱，用自带的无采样虚拟乐器演奏，完成混音与母带处理，再交给你的DAW。所有声音都在渲染时实时计算，不含任何采样、循环素材或录音。

- **作曲**：乐句与曲式、和声与声部进行、旋律塑造、张力与高潮规划；智能体会用内置检查自审乐谱。
- **编曲与配器**：28 种乐器的音域与最佳音区、平衡、重叠、和弦排列、独奏下的伴奏、全奏与高潮。
- **风格**：深入的爵士技法（按速度区分的律动、行走贝斯、叮叮镲与伴奏和弦、引导音线条、比波普语汇），以及布鲁斯、摇滚、灵魂乐、放克、浩室、科技舞曲、鼓打贝斯、嘻哈、K-pop、雷鬼、非洲流行、巴洛克、古典、浪漫、电影配乐、Lo-fi 与氛围音乐。
- **39 种无采样虚拟乐器**：物理建模、FM、加法与减法合成。电钢琴、立式贝斯、颤音琴、带延音踏板的钢琴、旋转音箱风琴、刷子爵士鼓、两套模拟鼓机、独奏小提琴/中提琴/大提琴、弦乐与铜管合奏、合成器等，每件乐器都标有真实度等级。
- **用代码混音与母带**：分轨均衡、压缩与混响发送，合成脉冲混响，总线粘合压缩，真峰值限制器，BS.1770 响度测量。
- **交付到 DAW**：标准 MIDI 文件，以及开放的 DAWproject 格式（`.dawproject`），任何支持该格式的 DAW都能导入。

## 安装

把此文件夹复制到智能体的技能目录（Claude Code 为 `~/.claude/skills/music-craft/`）。需要 Python 3.10 以上及 numpy、scipy；numba 为可选项，可加速物理建模小提琴（`"params": {"model": "physical"}`），未安装时自动改用信号模型。

```
pip install numpy scipy
python tests/test_engine.py
```

## 使用

用平常的话提出需求即可：

- “写一首 F 调中速摇摆的爵士四重奏，颤音琴主奏，四分钟左右。”
- “一首英雄古典风格的小提琴奏鸣曲第一乐章，大约七分钟。”
- “把这段旋律改编成弦乐四重奏。” · “我的混音听起来很浑浊。”

智能体按照 `SKILL.md` 规划曲式与高潮、写谱、检查、渲染，并修正测量中发现的问题。手动运行：

```
python scripts/mc.py instruments
python scripts/mc.py build path/to/score.json --stems
```

乐谱格式与全部命令见 `references/score-format.md`。

## 许可

依据 [PolyForm Strict License 1.0.0](LICENSE)，非商业用途免费：可以使用，但不得修改或再分发。商业用途（发行作品、受托创作、营利频道等）需另行获得许可，详见 [COMMERCIAL.md](COMMERCIAL.md)。许可方不对本软件为你渲染的音乐主张著作权。来源说明见 [NOTICE.md](NOTICE.md)。法律效力以英文 LICENSE 为准。
