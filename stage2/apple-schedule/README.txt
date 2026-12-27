Apple silicon AutoMix 的原始速率计算与双轨时间表适配

来源
macOS Tahoe 26.0 (25A354) ARM64e，_SonicKit_MusicKit_Packages。
SteppedSchedule.TimeStretchingStep.playbackRate 位于 0x272207aa0，文件偏移 0x74aa0。
build.py 核对框架 SHA-256、playbackRate 的九条指令和 timeRange（0x272207ac4）的五条指令，再把指令原样写入 Android ELF。
C ABI 适配层把结构体地址传到 Swift 的 x20。timeRange 例程通过 x8 写回 48 字节的区间。

接口
apple_schedule.h 暴露 am_apple_playback_rate，输入结构保留三个区间，依次为原曲时间、拉伸后的曲目时间和统一转场时间。只读访问前两个区间，由 Apple 原始指令计算速率。拉伸后区间的长度不为正时返回 0。
分步调度的默认步长为 0.2 秒，静态有效步长区间为 0.0001–1.0 秒。这些数值来自 SteppedSchedule 的 getter，描述分步的时间间隔。速率上下限和实际采用 continuous 还是 stepped 需要沿规划器继续查证。

双轨时间表
inspect_swift.py 从同一构建的主 dyld 缓存及 .01 子缓存读取 Swift 反射字段，结果见 ../evidence/apple-schedule-fields.txt。SteppedSchedule 保存 playbackAlignmentSchedule、timeStretchingSchedule、automationSchedule 和 playbackEndState。TimeStretchingSchedule 保存每轨的 StepTimeCalculator 与 PlaybackTimeCalculator。两个 SongSteps getter 在运行时读取计算器并汇合到同一函数 0x272206b48，因此不能把两个 getter 名当作序列化数组键。反射字段本身也不足以确定外部编码格式。
am_apple_select_dual 接收已经物化的 Apple 步骤，在统一转场时钟上分别选择两轨的步骤，并调用移植的原始 ARM64 例程读取区间和速率。适配层使用左闭右开区间，空档返回无步骤。调用者在播放前验证每轨数组，然后保持数组不可变。测试使用手写的区间来覆盖边界。

构建与验证
在项目根目录执行下列 PowerShell 命令，Zig 0.15.2 用于链接 Android ARM64 ELF。
uv run --no-project --python 3.12 --with ziglang==0.15.2 python -c "from pathlib import Path; import sys, subprocess, ziglang; zig=Path(ziglang.__file__).parent/'zig.exe'; sys.exit(subprocess.run([sys.executable,'stage2/apple-schedule/build.py','--zig',str(zig),'--planner','stage2/build/frameworks/_SonicKit_MusicKit_Packages','--output','stage2/build/apple-schedule']).returncode)"
./stage2/apple-schedule/smoke.ps1 -Transport <adb devices 显示的测试机传输名>

独立测试程序请求 Android 系统链接器加载 .so，运行 27 项检查，覆盖两个原始例程、步长常量、双轨重叠、三时钟映射、生成边界和步骤组装。仅在配置中的测试机上执行并清理设备端临时文件。测试未注入 Apple Music。

Android 的实际接线
MediaCodecAudioRenderer.setPlaybackParameters() 委托给各自的 AudioSink。DefaultAudioSink 初始化后把请求留到 afterDrainPlaybackParameters，由 handleBuffer() 在当前缓冲完成并排空处理器后应用。局部速率变化会经 SonicAudioProcessor，具体格式由 canApplyPlaybackParameters 决定。ExoPlayerImplInternal.setPlaybackParametersInternal() 走全局 mediaClock，不能作为两轨的独立控制入口。
本轮移植的步骤生成
0x272206b48 先调用 0x2721d7e9c 生成转场时钟上的边界，再用 0x2721d5138 把边界映射到原曲和拉伸后的时间。0x272206768 把相邻三时钟点打包为步骤。当前库已串起边界生成、时间映射、步骤组装和双轨选步。实机测试提供手写的锚点和速率坡道。
am_apple_generate_boundaries 直接移植 0x2721d7e9c 已核验的数值与分支规则。调用者传入严格递增的有限锚点、正步长和不重叠的输出缓冲。失败时丢弃输出。保留逐次浮点加法和尾部锚点规则，不把它替换成固定间隔的绝对时间计算。
verify_boundaries.py 在 Unicorn 中执行原始 Apple 指令和实际编译的 Android ARM64 ELF，对 309 组锚点作逐位比较。原始例程的 Swift 数组分配和指针认证由测试装置处理，浮点和边界分支来自原始二进制。结果见 ../evidence/apple-step-boundaries.txt。
uv run --no-project --python 3.12 --with unicorn==2.1.4 --with pyelftools==0.32 python stage2/apple-schedule/verify_boundaries.py stage2/build/frameworks/_SonicKit_MusicKit_Packages stage2/build/apple-schedule/libam_apple_schedule.so

剩余接线
先从 Apple 规划器的实际输出取得两轨起点和速率坡道，包括与上一次转场的衔接状态。接着用真实调度测量两路 Android AudioSink 对排空缓冲后生效时序的影响。Apple Music 播放尚未修改。

macOS 的播放端入口
同一 Tahoe 构建内，SmartTransitionSongData.speedRampMappings 提供每轨的 [CMTimeMapping]?。AVFCore 的 AVPlayerItem.setSpeedRamp: 接收装箱后的 CMTimeMapping，并通过 Fig playback item 设置 SpeedRampData。具体地址见 ../evidence/apple-speed-ramp-handoff.txt。静态证据提供了两处可观察入口，实际曲对仍需在 Apple silicon 主机上核对上下游是否全量对应。
无 Mac 时可从原始框架复查规划输入、默认 .stepped 配置和双轨区间转换。见 ../evidence/macos-planner-bridge.txt。已确认 source 来自原曲时间区间，target 来自拉伸后的曲目时间区间。
am_apple_step_to_media_mapping 在 Android ARM64 ELF 上把已生成的步骤投影为 96 字节 CoreMedia 映射。支持固定 10^9 timescale 的有限时间和可表示时长。换算结果保留端点量化及 Rounded 标志。600 组映射与原始 CoreMedia ARM64 指令逐字节一致，见 ../evidence/apple-coremedia-mapping.txt。安卓版规划输入的字段对照见 ../evidence/android-planner-inputs.txt。
uv run --no-project --python 3.12 --with unicorn==2.1.4 --with pyelftools==0.32 python stage2/apple-schedule/verify_coremedia_mapping.py 'stage2/build/macos-cache/25A354__MacBookPro17,1/System/Library/dyld/dyld_shared_cache_arm64e' stage2/build/apple-schedule/libam_apple_schedule.so

am_apple_infer_loudness_frequency 保留原规划器 0x2721ab73c 的 64 字节频率推导代码。此入口对应缺省 samplingFrequency 的分支。输入为样本数组长度和正确的分析时长，返回状态保留 Apple 可选值语义。与 FlexAnalysis 和空间时序有关的静态分支见 ../evidence/macos-planner-optional-inputs.txt。
am_apple_catalog_duration_seconds 复用 _SonicKit_MusicKit 里标准曲库路径的时长转换。build.py 默认从 --planner 的同一目录读取此框架，可用 --sonic 指定路径。原分析时长与播放资源时长的来源见 ../evidence/apple-analysis-duration.txt。
uv run --no-project --python 3.12 --with unicorn==2.1.4 --with pyelftools==0.32 python stage2/apple-schedule/verify_loudness_frequency.py stage2/build/frameworks/_SonicKit_MusicKit_Packages stage2/build/apple-schedule/libam_apple_schedule.so
inspect_cm_mappings.py 读取已确认归属的两轨 arm64 原始映射。每条 96 字节，按 source.start、source.duration、target.start、target.duration 排列，整段文件连续存放结构体。使用整数分数保留时间和区间速率比，并保留每个 CMTime 的原始标志和 epoch。
python stage2/apple-schedule/inspect_cm_mappings.py --outgoing outgoing.bin --incoming incoming.bin

三时钟映射
clock_assembly.py 重定位 Tahoe 25A354 的 0x2721d5138 及其辅助函数。ARM64e 返回地址签名改为标准 Android ARM64 返回方式，跨块跳转和 1e-6 常量读取改为 ELF 本地重定位。Apple 的 log、exp 导入改由调用者提供，在实机测试中用 Android libm。坡道窗口取原曲时间，映射输出原曲时间、拉伸后的曲目时间和统一转场时间。
verify_clock.py 对原始 ARM64 和 Android ELF 使用相同的 log/exp，520 组输出逐位一致。这个对照验证了映射指令及适配，尚未比较 Apple 和 Android 各自 libm 的末位差异。实机加载 Android libm 检查了变速结果和双轨组合。
uv run --no-project --python 3.12 --with unicorn==2.1.4 --with pyelftools==0.32 python stage2/apple-schedule/verify_clock.py stage2/build/frameworks/_SonicKit_MusicKit_Packages stage2/build/apple-schedule/libam_apple_schedule.so
构建烟测程序时需要 Android ARM64 libm.so，默认路径为 stage2/build/deps/android-libm.so。build.py 也接受 --libm 参数，可传入 Android NDK 的 ARM64 链接库。当前工作区中的副本来自核验后的 948d64e1，实机运行时使用系统提供的库。

播放资源时长策略
am_apple_duration_complexities 返回时长条件允许的候选位掩码。输入为同一音频版本的预期时长和可选的已加载资源时长，单位为秒。调用方需要与规划器的其他条件取交集。am_apple_fallback_duration 返回专用备用交叉淡化候选计算使用的时长。
verify_duration_policy.py 在 Unicorn 里用 Tahoe 原始分支和候选表核对 Android ARM64 ELF，共 588 组时长输入。Android 上游资源时长的来源见 ../evidence/apple-playback-duration-policy.txt。
uv run --no-project --python 3.12 --with unicorn==2.1.4 --with pyelftools==0.32 python stage2/apple-schedule/verify_duration_policy.py 'stage2/build/macos-cache/25A354__MacBookPro17,1/System/Library/dyld/dyld_shared_cache_arm64e' stage2/build/frameworks/_SonicKit_MusicKit_Packages stage2/build/apple-schedule/libam_apple_schedule.so

自动化坡道求值
ContinuousSchedule.Automation.value(at:) 在 0x2721f6d68 将选中的坡道交给 0x2721fb4ec。am_apple_automation_ramp_value 移植后者的时间比较、曲线分派和插值。调用者需要提供 Apple 坡道的端点、时间范围与原始曲线标签，以及 log2、sqrt、pow、exp2 回调。选段和坡道生成属于上游调度。Android 接口用 NaN 表示原例程的无效边界断言。
verify_automation.py 使用共享数学回调，对照 Tahoe 原始指令和实际编译的 Android ARM64 ELF。覆盖区间前后及边界和八个曲线标签，共 800 组逐位一致。这项验证隔离数学库差异，备用候选在运行时选出的具体曲线仍需确认。
uv run --no-project --python 3.12 --with unicorn==2.1.4 --with pyelftools==0.32 python stage2/apple-schedule/verify_automation.py stage2/build/frameworks/_SonicKit_MusicKit_Packages stage2/build/apple-schedule/libam_apple_schedule.so

步进调度的自动化采样
SteppedSchedule.Automation 的 points 和 ramps getter 都经 0x272200568 生成样本。该例程先计算统一转场时钟上的边界，再映射为原曲、拉伸后曲目和统一转场时间。采样使用原曲时间（0x272200684 和 0x272200780），输出保留三种时钟（0x2722007dc–0x2722007e0）。
am_apple_pack_automation_ramps 实现 0x2721f5eb8–0x2721f5ef8 的相邻点组装。坡道取前一点的曲线标签和两点的值及时间。曲线标签大于 251 时结束迭代；允许两点的时间相等。Android 接口将无序时间及输出容量不足作为显式错误。
am_apple_sample_automation 接收已映射时间点、原始自动化点和已组装坡道。有原始自动化点时，首点之前使用首值。随后从后向前选择包含采样时刻的坡道，两端均包含，所以共用边界由后一条坡道覆盖。没有匹配时用末值。没有自动化点时使用 initialValue。这些分支来自 0x272200688–0x2722007a0。
测试机 948d64e1 的独立 ARM64 烟测覆盖相邻点的标签继承、重复时间、终止标记、容量错误和单点自动化。

备用转场的默认增益
备用候选在 0x2721bee40 将样式 ID 1 传给 0x2721c31d0，最终进入 0x2721bf66c 并通过样式提供器查询该 ID。构建从哈希固定的 Tahoe TransitionStyles.json 提取该样式的双轨 GAIN/out_gain 默认值，检查相对位置覆盖整个候选区间。原曲 1→0 使用 ease-in-0.5（标签 0），下一首 0→1 使用 ease-out-0.5（标签 64）。标签可从 0x2721f74fc 的序列化入口复查。
am_apple_fallback_gain_ramps 把资源的增益默认值放进原始候选区间。测试机独立程序通过 35 项检查，其中覆盖两轨时间、标签、中点增益和拒绝过短曲目。构建若使用单独保存的同版资源，可通过 --styles 传入其路径。
0.3.1 接入 Android PlayerAudioFadeControl。两轨均有渐进式上游时长且 Tahoe 时长掩码只剩备用候选时，模块等待 Android AutoMix 成功建立同一曲对的调度。只有两轨周期从零开始、周期时长与所选资源时长匹配，且尚未到两种方案的转场点时，才覆盖起点与区间。应用增益时两路共用主曲时间，使用 Android 的双轨渲染消息和本机 libm。当前调度消息间隔由适配层设为 20 毫秒，普通构建尚未遇到自然命中该分支的曲对。日志分别记录钩子注册、候选启用和两轨首次发送中间增益。
0.3.1 的普通构建与专用测试构建已在 948d64e1 完成同曲对对照。普通版使用原 Android 转场，记录 4423.357 毫秒的进轨 sink-play 至出轨首次 sink-stop 间隔。测试构建通过 build.ps1 -TestFallbackPlayback 生成，只对已知两条资源跳过候选筛选。测试实测 Tahoe 设置的区间起点为 169084625 微秒，Android 在 169093135 微秒启动，两路首次中间增益分别为 0.99011844 和 0.14023374。两路均写入 PCM，采样期间欠载计数为零。进轨 sink-play 至出轨首次 sink-stop 间隔为 1405.128 毫秒，此值反映 AudioTrack 调用时间，不能用来推断实际声学重叠。普通包已重新安装。

节拍候选的速度关系
0x2721bb8b0 和 0x2721c8f8c 调用 0x27219f0e8，比较选定的两曲速度。Apple 按缓存中的标签 0、1、2 比较下一首的半速、同速和倍速，以自然对数距离最小者为准。同距时保留先出现的标签。精确匹配走单独分支。需拉伸时，调用方从 0x27221e420 选 0.16 或 0.287 的对数容差。容差约束速度关系筛选，实际变速曲线还须由候选布局生成。
am_apple_tempo_relationship 支持 BPM 及每拍秒数。verify_tempo.py 在 Unicorn 中运行 Tahoe 原始比较和循环，仅替代 Swift 存储分配、释放及双方日志数学函数；1568 组与原例程低字节标签一致。测试机独立 ARM64 检查累计通过 37 项。当前 API 尚未由 LSPosed 播放路径调用。
uv run --no-project --python 3.12 --with unicorn==2.1.4 --with pyelftools==0.32 python stage2/apple-schedule/verify_tempo.py stage2/build/frameworks/_SonicKit_MusicKit_Packages stage2/build/apple-schedule/libam_apple_schedule.so

候选区间的平均速度
在 0x2721b69e8 和 0x2721b6a04，候选布局分别对两轨的分段计算平均 BPM。0x2721b8308–0x2721b831c 从每段首尾拍的实际时间和间隔数计算 BPM，再按 0x2721b8338–0x2721b833c 做逐段等权平均。0x2721b6a28 把两轨均值交给半速、同速、倍速选择，并在 0x2721b6c4c 保存关系标签。
am_apple_candidate_mean_bpm 接收已经解析好的分段。verify_tempo.py 的 200 组分段均值与原始计算指令逐位一致，测试机的独立 ARM64 程序累计通过 39 项检查。当前尚未移植布局上游的候选分段选择与下游的速率坡道生成。

半速和倍速候选的入轨边界
0x2721b6bd8 按标签 0 进入 Doubled incoming candidate region。0x2721b841c–0x2721b8468 将候选跨度加倍、限制在可用范围内，再从终点序号减去跨度。在 0x2721b84b8 查找序号完全相同的下拍。
0x2721b6bf0 按标签 2 进入 Halved incoming candidate region。0x2721b88a4–0x2721b88e0 对跨度做整数除二，再从终点序号减去结果。在 0x2721b8930 查找序号相同的拍。两条路径都按原数组顺序取第一个匹配。没有匹配时候选构造会失败。
am_apple_scaled_incoming_boundary 接收已解析的终点、跨度和拍序列。300 组测试通过 Unicorn 中的原始整数计算核对目标序号，并检查 Android 端命中、不命中和重复序号。上游分段和双轨变速仍待接线。

速率坡道的端点放置
0x27219538c 和 0x2721953c4 分别为两轨调用自动化生成器。参数包含由策略协议提供的两端速率。生成器识别 timeStretchingRate 时，在 0x272195974–0x2721959d4 用样式端点的相对位置与秒偏移定位时间，将结果限制到候选区间内。若端点颠倒，原实现将两点压缩到其中点。0x272195a14 和 0x272195a1c 写入线性曲线标签 128。连续调度在 0x2721febc4 取首段 rate automation 交给时钟映射。
am_apple_resolve_rate_ramp 将端点放置及速率封装到现有时钟入口所需的结构。350 组与 Tahoe 原始端点算术逐位一致。Android 播放路径尚未使用此入口。

节拍匹配策略的两轨起止速率
0x27219566c 的拍段候选分支返回位于 0x29a900630 的 Swift witness 表。查表并解析缓存重定位后，四个速率槽依次指向 0x2721949c4、0x272194e4c、0x272194e50、0x2721949c4。主曲起速和入轨终速均为 1。主曲结束速率用候选时长与修正后入轨时长的比值计算，见 0x272194bfc 和 0x272194c58。修正系数在 0x272194eb4–0x272194ed0 用原拍间隔数及半速、同速、倍速表计算。入轨起速来自辅助线性坡道在入轨起点的原始求值，见 0x272194cb8。
am_apple_beat_matched_rates 接收已解析的候选区间、拍间隔数和未加标志的速度关系。300 组四速率输出与 Tahoe 指令逐位一致，测试机独立 ARM64 程序通过 42 项检查。完整候选选择以及 Android 播放应用仍待接入。

双轨变速步骤组装
am_apple_build_beat_matched_steps 从已选候选的区间、拍数、样式 ID、对齐原点及转场锚点生成两条速率步骤序列。入口串起上述 Tahoe 计算，按轨复用临时缓冲区。任一轨组装失败时，两轨可用步骤计数均归零。
测试机 948d64e1 的 ARM64 程序累计通过 45 项检查。新增用例用固定的候选参数验证同一转场时刻选到主曲加速和入轨减速，以及入轨缓冲区不足时的失败行为。候选参数来自测试用例，自动选择实际曲对和渲染器应用仍待接入。

原始节拍匹配样式的坡道位置
构建从哈希固定的 Tahoe TransitionStyles.json 提取样式 6–12 两轨的 TimeStretching/ts_rate。先按 0x272195774–0x272195810 把效果位置映射到候选区间，再按 0x272195850 和 0x272195974–0x2721959d4 在效果区间内放置速率端点。端点速率由策略查表结果提供。
测试机累计通过 47 项检查，新增用例覆盖样式 10 的末四分之一、样式 11 的后半段及拒绝无变速的样式 1。样式 ID 仍由调用方提供。

节拍候选的小节评分条件
0x2721ba83c–0x2721baa98 先按速度关系缩放入轨小节数，再除以主曲小节数。标签 0 整数除二，标签 1 不变，标签 2 加倍。任一计数低于 1 时比值缺省。0x2721bb178 要求缩放后小节数相同，0x2721bb340 要求匹配数至少为 8。该判定会进入候选评分，作用范围是这项评分条件。
am_apple_candidate_bars 计算比值和八小节标志。360 组条件及比值通过原始 ARM64 数值分支对照，测试机独立 ARM64 程序累计通过 51 项检查。上游的实际小节区间选取与下游的全候选评分仍待接入。

候选分数汇总
0x2721b2864 按原顺序将基础权重乘以每个评分因子。乘积为正时，再加上传入的重叠时长乘以 0.001。常量来自 0x27221e188。am_apple_candidate_score 保持乘法顺序及独立的乘加运算，350 组与 Tahoe 原始 ARM64 汇总结果逐位一致。测试机独立程序累计通过 52 项检查。
am_apple_style8_score 移植了 0x2721b9790–0x2721b9894 的样式 8 评分。速度标签低字节大于 251 时权重为零，入轨前段显著人声系数为 0.75，缺省小节比和缺省响度比分别取 0 和 1。按原始顺序把这四个因子交给基础权重为 10 的汇总函数。给两端提供相同的辅助函数结果，416 组与 Tahoe ARM64 逐位一致。测试机 948d64e1 的独立 ARM64 程序累计通过 53 项。入轨人声及响度比的实际曲目计算和播放接入仍待完成。

入轨尾部响度比
am_apple_trailing_loudness_ratio 按 0x27219b544–0x27219b554 的闭区间筛选及 0x27219ac14–0x27219ac48 的顺序求和计算两个区间的平均响度。按 0x2721bab04–0x2721bae8c，尾部区间从入轨候选终点开始，两段平均响度都为负时返回候选区间均值除以尾部均值。缺人声图、缺响度样本或尾部区间倒置时不输出比值。

节拍候选的 0x2721b1c40–0x2721b1c60 使用与 0x2721b0ee0–0x2721b0ef0 相同的两个入轨边界访问器，将终点减去起点，随后在 0x2721bad24–0x2721bad34 把所得时长加到入轨终点。am_apple_style8_beat_score 用该时长计算响度比，并直接传给样式 8 评分。测试机 948d64e1 累计通过 56 项独立 ARM64 检查，新增用例覆盖响度比参与评分和缺人声图时的默认系数。实际曲目分析数据仍待接入。

入轨前段人声
0x2721a4360–0x2721a4378 筛选与前段闭区间相交的人声活动区间，0x2721a45dc 取强度标签最大值，空集返回 5。0x2721ba580 和 0x2721ba63c 将标签 5 与低于 3 的标签排除。am_apple_style8_beat_score 从 0x2721bc3c0–0x2721bc42c 移植了从入轨起始拍编号减 4 并查找首个匹配拍的步骤，再按 0x2721bc524–0x2721bc538 读取其曲内起点作为前段终点。未找到该拍时，人声项取默认权重。测试机 948d64e1 累计通过 58 项独立 ARM64 检查，覆盖查找到或缺失目标拍、边界相交、缺省标签和空图。
样式 8 的速度兼容性
0x2721bb850–0x2721bb8b0 将两轨候选速度及各自单位标签传给 0x27219f0e8。样式 8 走常规阈值，允许原逻辑产生的半速、同速和倍速匹配。am_apple_style8_beat_score 现在接收已解析的两轨速度，从移植的速度关系函数得到兼容标签。缺项或超出阈值时，该候选得分为零。测试机 948d64e1 累计通过 59 项独立 ARM64 检查，覆盖混合单位、超出常规阈值及缺项。由曲目分析选取候选速度的步骤仍待接入。

样式 8 按候选起始拍取速度
0x27219df5c–0x27219e050 顺序扫描速度分析区段，取首个覆盖候选起始拍的区段。0x27219e008 将末端拍号减一再作包含比较。Android 入口使用等价的右端排除区间，入轨起始拍也用于前段人声窗口。测试机通过全部 59 项检查，速度候选测试覆盖相邻区段交界与最后一个区段结束后的缺省路径。区段仍需从实际曲目的分析数据构造。


样式 8 候选排序
am_apple_rank_style8 对调用方已经解析的候选位置逐一运行 Tahoe 样式 8 评分，过滤无效得分并返回最高分和并列数量。验证 Tahoe 的同分处理前，按输入顺序保留首个最高分。测试机 948d64e1 已通过 64 项 ARM64 检查，新增覆盖有效候选胜出、最高分并列、全组速度不匹配。Android 7.0.3 的 BPM 模型包含 main、beginning、ending 和 percentDeviation，Beats 模型包含毫秒拍点与小节点。这两个模型未发现直接按起止拍编号索引的速度段。实际曲目的速度段来源、候选位置构建与播放接入仍需验证。

Tahoe 速度段的生成入口
0x2721a17c8–0x2721a17f0 调用 0x27219d4f8，将生成的数组写入结构偏移 +0x40。0x2721bb850 和 0x2721bb870 从两轨各自的 +0x40 读取该数组，并按候选起始拍查询。由此可确认进入样式 8 的速度段由 Tahoe 客户端在规划流程中生成。上游原始分析数据仍可能由服务端提供。
0x27219d6fc 从 0x27221d0f0 读取 0.040000001，0x27219d870–0x27219d87c 将时间差与当前参考值的绝对偏差超过该阈值时跳到分段路径。0x27219d63c 和 0x27219daf8 检查累计条目是否至少为 5，条目的具体输入映射仍需确认。
0x27219e7d8–0x27219e7f4 按区间时长和拍间隔数计算 BPM，并在 0x27219d64c 或 0x27219db04 乘 0.5 完成半 BPM 量化。am_apple_segment_bpm 移植该数值步骤，测试机 948d64e1 已通过全部 66 项独立 ARM64 检查。分段边界生成和真实曲目接入尚未实现。

已解析节奏区间的分段
0x27219d5dc–0x27219d5f4 用首个区间时长初始化参考值。0x27219d870–0x27219d87c 比较下一段时长与当前均值，0x27219da7c–0x27219da98 比较拍号跨度。两项都通过时追加区间，0x27219ddd8 调用 0x27219e2d8 按输入顺序重算区间时长均值。任一项不通过时在 0x27219daec–0x27219db84 结算上一组，在 0x27219db84–0x27219ddbc 以当前区间开启新组。结算及尾组都检查至少五个输入区间。
am_apple_build_tempo_segments 接受已解析的区间起止拍号与时间，用上一组末区间的结束拍作为排除边界，按均值与拍号跨度计算量化 BPM。测试机 948d64e1 通过全部 68 项独立 ARM64 检查，新增用例覆盖时长变化、拍跨度变化、尾组及短组和容量不足。此处使用合成区间验证，尚未与完整 Tahoe 分段函数做逐输入对照。Android 原始数组到这些输入区间的映射仍待确认。
