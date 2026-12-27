package dev.amautomix.diagnostics;

import io.github.libxposed.api.XposedInterface;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.Consumer;

/** Detects Apple Music's Hi-Res Lossless audio quality setting across all
 *  supported host builds (1626/1629/1631/1635) via the unobfuscated
 *  {@code MediaPlaybackPreferences} singleton and hooks its setters for live updates. */
final class TahoeHiResGate {
    private static final String PREFS_CLASS =
            "com.apple.android.music.playback.preferences.MediaPlaybackPreferences";
    private static final String QUALITY_CLASS =
            "com.apple.android.music.playback.model.AudioQuality";
    private static final String DOLBY_ATMOS_CLASS =
            "com.apple.android.music.playback.model.DolbyAtmosState";
    static final String HIGH_RES_LOSSLESS_NAME = "HIGH_RES_LOSSLESS";
    static final String DOLBY_ATMOS_OFF_NAME = "OFF";

    private TahoeHiResGate() {}

    /** Pure decision helper for unit tests and runtime gate evaluation. */
    static boolean isHiResLossless(boolean losslessEnabled, String wifiQuality, String cellularQuality) {
        if (!losslessEnabled) return false;
        return HIGH_RES_LOSSLESS_NAME.equals(wifiQuality)
                || HIGH_RES_LOSSLESS_NAME.equals(cellularQuality);
    }

    /** Pure decision helper: Dolby Atmos is enabled for any non-OFF state (e.g. AUTOMATIC / ALWAYS_ON). */
    static boolean isDolbyAtmosEnabled(String atmosState) {
        return atmosState != null
                && !atmosState.isEmpty()
                && !"null".equalsIgnoreCase(atmosState)
                && !DOLBY_ATMOS_OFF_NAME.equalsIgnoreCase(atmosState);
    }

    private static String qualityName(Object quality) {
        if (quality == null) return "null";
        if (quality instanceof Enum<?> e) return e.name();
        return quality.toString();
    }

    private static Object tryExistingInstance(Class<?> prefsClass) {
        try {
            Field f = prefsClass.getDeclaredField("instance");
            f.setAccessible(true);
            return f.get(null);
        } catch (Throwable ignored) {
            return null;
        }
    }

    private static boolean queryState(Object prefs, Method isLossless,
                                      Method getWifi, Method getCellular,
                                      Consumer<String> log, String phase) {
        try {
            if (prefs == null) return false;
            boolean lossless = Boolean.TRUE.equals(isLossless.invoke(prefs));
            String wifi = qualityName(getWifi.invoke(prefs));
            String cellular = qualityName(getCellular.invoke(prefs));
            boolean hiRes = isHiResLossless(lossless, wifi, cellular);
            if (log != null && phase != null) {
                log.accept("tahoe-hires-gate phase=" + phase
                        + " enabled=" + hiRes
                        + " lossless=" + lossless
                        + " wifi=" + wifi
                        + " cellular=" + cellular);
            }
            return hiRes;
        } catch (Throwable failure) {
            if (log != null && phase != null) {
                log.accept("tahoe-hires-gate phase=" + phase
                        + " error=" + failure.getClass().getSimpleName());
            }
            return false;
        }
    }

    private static boolean queryState(Method getInstance, Method isLossless,
                                      Method getWifi, Method getCellular,
                                      Consumer<String> log, String phase) {
        try {
            return queryState(getInstance.invoke(null), isLossless, getWifi, getCellular, log, phase);
        } catch (Throwable failure) {
            if (log != null && phase != null) {
                log.accept("tahoe-hires-gate phase=" + phase
                        + " error=" + failure.getClass().getSimpleName());
            }
            return false;
        }
    }

    static boolean install(XposedInterface xposed, ClassLoader loader,
                           Consumer<Boolean> onChanged, Consumer<String> log) {
        return install(xposed, loader, onChanged, null, log);
    }

    static boolean install(XposedInterface xposed, ClassLoader loader,
                           Consumer<Boolean> onChanged,
                           Consumer<Boolean> onDolbyAtmosChanged,
                           Consumer<String> log) {
        try {
            Class<?> prefsClass = Class.forName(PREFS_CLASS, false, loader);
            Class<?> qualityClass = Class.forName(QUALITY_CLASS, false, loader);
            Method getInstance = prefsClass.getDeclaredMethod("getInstance");
            Method isLossless = prefsClass.getDeclaredMethod("isLosslessEnabled");
            Method getWifi = prefsClass.getDeclaredMethod("getWifiAudioQuality");
            Method getCellular = prefsClass.getDeclaredMethod("getCellularAudioQuality");
            getInstance.setAccessible(true);
            isLossless.setAccessible(true);
            getWifi.setAccessible(true);
            getCellular.setAccessible(true);

            Object existingPrefs = tryExistingInstance(prefsClass);
            boolean initial = false;
            AtomicBoolean initialSynced = new AtomicBoolean(false);
            if (existingPrefs != null) {
                initial = queryState(existingPrefs, isLossless, getWifi, getCellular, log, "init");
                if (onChanged != null) onChanged.accept(initial);
            } else if (log != null) {
                log.accept("tahoe-hires-gate phase=init-deferred reason=prefs-not-ready");
            }

            Method setLossless = prefsClass.getDeclaredMethod("setLosslessEnabled", boolean.class);
            Method setWifi = prefsClass.getDeclaredMethod("setWifiAudioQuality", qualityClass);
            Method setCellular = prefsClass.getDeclaredMethod("setCellularAudioQuality", qualityClass);
            setLossless.setAccessible(true);
            setWifi.setAccessible(true);
            setCellular.setAccessible(true);

            XposedInterface.Hooker refreshHook = chain -> {
                Object result = chain.proceed();
                boolean updated = queryState(getInstance, isLossless, getWifi, getCellular, log, "update");
                if (onChanged != null) onChanged.accept(updated);
                return result;
            };
            xposed.hook(setLossless).setExceptionMode(XposedInterface.ExceptionMode.PROTECTIVE)
                    .intercept(refreshHook);
            xposed.hook(setWifi).setExceptionMode(XposedInterface.ExceptionMode.PROTECTIVE)
                    .intercept(refreshHook);
            xposed.hook(setCellular).setExceptionMode(XposedInterface.ExceptionMode.PROTECTIVE)
                    .intercept(refreshHook);

            Method getAtmosRef = null;
            if (onDolbyAtmosChanged != null) {
                try {
                    Class<?> atmosClass = Class.forName(DOLBY_ATMOS_CLASS, false, loader);
                    Method getAtmos = prefsClass.getDeclaredMethod("getDolbyAtmosState");
                    Method setAtmos = prefsClass.getDeclaredMethod("setDolbyAtmosState", atmosClass);
                    getAtmos.setAccessible(true);
                    setAtmos.setAccessible(true);
                    getAtmosRef = getAtmos;
                    if (existingPrefs != null) {
                        boolean initialAtmos = queryDolbyAtmos(existingPrefs, getAtmos, log, "init");
                        onDolbyAtmosChanged.accept(initialAtmos);
                        initialSynced.set(true);
                    } else if (log != null) {
                        log.accept("tahoe-dolby-exclusive-gate phase=init-deferred reason=prefs-not-ready");
                    }
                    xposed.hook(setAtmos).setExceptionMode(XposedInterface.ExceptionMode.PROTECTIVE)
                            .intercept(chain -> {
                                Object result = chain.proceed();
                                boolean updatedAtmos = queryDolbyAtmos(getInstance, getAtmos, log, "update");
                                onDolbyAtmosChanged.accept(updatedAtmos);
                                return result;
                            });
                } catch (Throwable atmosFailure) {
                    if (log != null) {
                        log.accept("tahoe-dolby-exclusive-gate unavailable reason="
                                + atmosFailure.getClass().getSimpleName() + ":" + atmosFailure.getMessage());
                    }
                }
            } else if (existingPrefs != null) {
                initialSynced.set(true);
            }

            if (!initialSynced.get()) {
                final Method atmosGetter = getAtmosRef;
                xposed.hook(getInstance).setExceptionMode(XposedInterface.ExceptionMode.PROTECTIVE)
                        .intercept(chain -> {
                            Object prefs = chain.proceed();
                            if (prefs != null && initialSynced.compareAndSet(false, true)) {
                                boolean hiRes = queryState(prefs, isLossless, getWifi, getCellular, log, "lazy-init");
                                if (onChanged != null) onChanged.accept(hiRes);
                                if (onDolbyAtmosChanged != null && atmosGetter != null) {
                                    boolean atmos = queryDolbyAtmos(prefs, atmosGetter, log, "lazy-init");
                                    onDolbyAtmosChanged.accept(atmos);
                                }
                            }
                            return prefs;
                        });
            }
            return initial;
        } catch (Throwable failure) {
            if (log != null) {
                log.accept("tahoe-hires-gate unavailable reason="
                        + failure.getClass().getSimpleName() + ":" + failure.getMessage());
            }
            return false;
        }
    }

    private static boolean queryDolbyAtmos(Object prefs, Method getAtmos,
                                           Consumer<String> log, String phase) {
        try {
            if (prefs == null) return false;
            String state = qualityName(getAtmos.invoke(prefs));
            boolean enabled = isDolbyAtmosEnabled(state);
            if (log != null && phase != null) {
                log.accept("tahoe-dolby-exclusive-gate phase=" + phase
                        + " enabled=" + enabled + " state=" + state);
            }
            return enabled;
        } catch (Throwable failure) {
            if (log != null && phase != null) {
                log.accept("tahoe-dolby-exclusive-gate phase=" + phase
                        + " error=" + failure.getClass().getSimpleName());
            }
            return false;
        }
    }

    private static boolean queryDolbyAtmos(Method getInstance, Method getAtmos,
                                           Consumer<String> log, String phase) {
        try {
            return queryDolbyAtmos(getInstance.invoke(null), getAtmos, log, phase);
        } catch (Throwable failure) {
            if (log != null && phase != null) {
                log.accept("tahoe-dolby-exclusive-gate phase=" + phase
                        + " error=" + failure.getClass().getSimpleName());
            }
            return false;
        }
    }
}
