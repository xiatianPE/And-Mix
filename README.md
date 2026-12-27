# And-Mix

面向 Android 平台 Apple Music 的 Xposed 音频增强与智能混音模块，提供 **Core 26 / Core 27 双核智能过渡**、**杜比全景声（Dolby Atmos）多声道支持**、**高精度重采样**以及基于用户态 `usbdevfs` 的 **USB DAC 独占输出**。

---

## 核心特性

### 1. 双核智能混音（Core 26 / Core 27）
- **完整策略决策链路**：按 `BEAT_MATCHED` → `SMART` / `DEAD_AIR` → `FALLBACK` 优先级自动规划两首曲目之间的过渡窗口、起止锚点与增益/滤波自动化曲线。
- **Core 26（标准模式）**：支持经典 Beat-Matched（Style 8 / 9 / 12）、Smart（Style 3 / 33 / 4 / 44，含动态混响尾音）、Dead-Air 静音裁剪与等功率 Fallback。
- **Core 27（进阶模式）**：支持 Hip-Hop / Dance / Pop / Filtered 多风格配方（Style 15–20）与完整 `AURemixFX` 效果链（Filter A/B、Repeater、Gater、Flanger、TapeDelay、FreezeReverb）及多段阶梯变速。
- **实时节拍对齐与变速**：内置纯 C 实现的 `NewTimePitch` 变速不变调引擎，在过渡窗口内实现双轨节拍网格实时锁定。

### 2. 杜比全景声（Dolby Atmos）多声道支持
- 支持最高 **12 声道（7.1.4）** 空间音频 PCM 的多声道节拍拉伸、分组双二阶滤波（`TahoeBiquad`）与多声道 `TahoeDsp27` 处理。
- 支持空间时间对齐映射（`TahoeSpatialTiming`）与复杂度降级矩阵；立体声（2ch）路径保持零退化。
- **空间音频与独占互斥保护**：检测到开启杜比全景声时自动锁定并禁用 USB 独占开关，避免双声道 USB 小尾巴出现声道不匹配。

### 3. 高解析度无损（Hi-Res Lossless）门控
- 自动监测宿主「无损 / 高解析度无损」音频质量设置（含冷启动延迟同步），在开启高解析度无损时自动回退至交叉淡入淡出，保持与官方一致的兼容边界。

### 4. 高精度重采样
- 内置 **SoXR（VHQ）** 与纯 C **Kaiser-Sinc 多相重采样**双引擎，支持 16 / 24 / 32-bit PCM 处理。
- 支持自定义目标采样率、输出位深与引擎切换，并针对独占模式与系统混音模式自动选择最优采样率策略。

### 5. USB DAC 独占输出（UAC1 / UAC2）
- 直接通过 Linux `usbdevfs` 提交异步等时（ISO）URB，绕过 Android 系统重采样与混音器，支持 UAC1 / UAC2 与异步反馈端点时钟同步。
- 支持 **硬件音量（Feature Unit）**、**高精度数字音量** 与 **固定 0 dB 满电平直通**三种模式；双轨过渡时自动执行原生混音与帧级对齐。
- 内置 USB ISO 端点异常检测与自动重连恢复，避免长时间播放后的偶发静默。

### 6. 原生风格设置页与无 Root 诊断
- 内嵌于 Apple Music 设置入口，提供现代化 Compose UI 控制面板。
- 支持无需 Root 权限导出完整运行诊断日志。

---

## 架构概览

```mermaid
flowchart LR
    AM["Apple Music 宿主<br/>(ExoPlayer / PlayerAudioFadeControl)"] -->|Xposed Hook| DIAG["TransitionDiagnostics<br/>策略调度 / 门控 / 生命周期"]
    DIAG --> PLAN["决策引擎<br/>Core 26 / Core 27 / SpatialTiming"]
    PLAN -->|过渡计划 & 自动化| PROC["TahoeAudioProcessor<br/>AudioProcessor 管线注入"]
    PROC --> PITCH["NewTimePitch (C/JNI)<br/>多声道变速不变调"]
    PITCH --> DSP["DSP 效果链<br/>TahoeLaneDsp / TahoeDsp27 / SmartPcm"]
    DSP --> RESAMP["HQ Resampler (C/JNI)<br/>SoXR / Kaiser-Sinc"]
    RESAMP -->|系统输出| TRACK["Host AudioTrack"]
    RESAMP -->|USB 独占开启| EXCL["TahoeExclusiveOutput<br/>双轨混音 & 音量控制"]
    EXCL --> UAC["uac2_usbdevfs (C/JNI)<br/>Linux usbdevfs ISO URB"]
    UAC --> DAC["外接 USB DAC"]
```

---

## 兼容性与环境要求

- **系统版本**：Android 12 及以上（`minSdk 31`，仅 `arm64-v8a`）
- **框架要求**：LSPosed（libxposed API 100+）
- **已适配 Apple Music Android 宿主构建号**：`1626` / `1629` / `1631` / `1635`（`7.1.0`）

---

## 仓库结构

```text
.
├── README.md
└── stage2/
    ├── android/               # 核心 Java 逻辑（策略规划、DSP、独占输出、Hook）与宿主单测
    │   ├── src/               # 模块核心源码
    │   ├── resources/         # Core 27 过渡风格配置（transition_styles_27.json）
    │   ├── exo-api/           # 编译期 ExoPlayer API 存根
    │   ├── test/              # 49 项宿主回归单测与 JNI 桥接测试
    │   └── test-host.ps1      # 完整原生 C + Java 宿主测试入口
    ├── android-gradle/        # Gradle Android 工程与 Compose 设置界面（COUI）
    ├── apple-schedule/        # 纯 C 移植的节拍调度、NewTimePitch、Smart 混响与滤波实现
    └── hq-resample/           # SoXR / Kaiser-Sinc 重采样与 Linux usbdevfs UAC1/2 原生引擎
```

---

## 构建与测试

### 前置依赖
- **JDK 21**（项目默认查找 `stage2/build/deps/zulu21.54.201-ca-jdk21.0.13.1-win_x64` 或系统 `JAVA_HOME`）
- **Zig**（用于交叉编译 `arm64-v8a` 原生 `.so` 与宿主机测试 `.dll`）
- **Python 3.10+**
- **Android SDK**（`compileSdk 37`）

### 1. 编译高精度重采样与 UAC 原生库
```powershell
python stage2/hq-resample/build_hq_resample.py
```
产出 `stage2/build/hq-resample/libam_hq_resample.so`（Android ARM64）与 `am_hq_resample.dll`（Windows 宿主测试）。

### 2. 运行全量原生 + Java 宿主回归测试
```powershell
powershell -ExecutionPolicy Bypass -File stage2/android/test-host.ps1
```
覆盖原生 C DSP 门禁与全部 **49 项** Java/JNI 回归测试（含 Core 26/27 规划、12 声道杜比全景声 DSP、重采样与独占混音器）。

### 3. 构建 Release APK
```powershell
cd stage2/android-gradle
.\gradlew.bat :app:assembleRelease
```
输出路径：`stage2/android-gradle/app/build/outputs/apk/release/app-release.apk`。

---

## 交流与免责声明

- **作者**：**YuanXiao & GeminiNeon**
- **QQ 交流群**：**799348690**

> [!WARNING]
> 本项目包含实验性音频底层特性（USB DAC 独占输出与固定 0 dB 直通）。启用**固定满电平输出**前，请务必确认后端连接了具备独立音量控制的耳放或功放设备，切勿直推入耳式耳机，以免损伤听力或设备。
> 本项目仅供技术研究与个人学习交流，不附带任何专有音频资源或宿主闭源程序。
