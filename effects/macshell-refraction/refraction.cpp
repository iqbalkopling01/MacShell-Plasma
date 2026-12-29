// SPDX-License-Identifier: MIT
// Bezel model derived from MacShell dockglass.frag (MIT); True Liquid Glass
// analytical smooth-minimum SDF, regularized circular-lens refraction, and
// fill-rate-optimized chromatic dispersion authored clean-room under MIT.
#include <effect/effect.h>
#include <effect/effecthandler.h>
#include <effect/effectwindow.h>
#include <core/rendertarget.h>
#include <core/renderviewport.h>
#include <opengl/glframebuffer.h>
#include <opengl/gltexture.h>
#include <opengl/glshadermanager.h>
#include <opengl/glshader.h>
#include <QCoreApplication>
#include <QCryptographicHash>
#include <sys/stat.h>
#include <QElapsedTimer>
#include <QFile>
#include <QFileInfo>
#include <QStandardPaths>
#include <QDBusContext>
#include <QDBusConnection>
#include <QDBusConnectionInterface>
#include <QDBusServiceWatcher>
#include <QDBusReply>
#include <QVariantMap>
#include <QVector2D>
#include <QVector4D>
#include <QDebug>
#include <opengl/eglcontext.h>
#include <map>
#include <cmath>
#include <array>
#include <vector>
#include <algorithm>
#include <numeric>
#include <core/backendoutput.h>
#include <core/renderloop.h>
#include <scene/backgroundeffectitem.h>
namespace KWin {
namespace {
constexpr const char *kKawaseDownFrag = R"GLSL(#version 140
uniform sampler2D sampler;
uniform vec2 halfpixel;
uniform float offset;
in vec2 texcoord0;
out vec4 fragColor;
void main() {
    vec2 lo = halfpixel;
    vec2 hi = vec2(1.0) - halfpixel;
    vec2 d = halfpixel * offset;
    vec4 sum = texture(sampler, clamp(texcoord0, lo, hi)) * 4.0;
    sum += texture(sampler, clamp(texcoord0 - d, lo, hi));
    sum += texture(sampler, clamp(texcoord0 + d, lo, hi));
    sum += texture(sampler, clamp(texcoord0 + vec2(d.x, -d.y), lo, hi));
    sum += texture(sampler, clamp(texcoord0 - vec2(d.x, -d.y), lo, hi));
    fragColor = sum * 0.125;
}
)GLSL";

constexpr const char *kKawaseUpFrag = R"GLSL(#version 140
uniform sampler2D sampler;
uniform vec2 halfpixel;
uniform float offset;
in vec2 texcoord0;
out vec4 fragColor;
void main() {
    vec2 lo = halfpixel;
    vec2 hi = vec2(1.0) - halfpixel;
    vec2 d = halfpixel * offset;
    vec4 sum = texture(sampler, clamp(texcoord0 + vec2(-d.x * 2.0, 0.0), lo, hi));
    sum += texture(sampler, clamp(texcoord0 + vec2(-d.x, d.y), lo, hi)) * 2.0;
    sum += texture(sampler, clamp(texcoord0 + vec2(0.0, d.y * 2.0), lo, hi));
    sum += texture(sampler, clamp(texcoord0 + vec2(d.x, d.y), lo, hi)) * 2.0;
    sum += texture(sampler, clamp(texcoord0 + vec2(d.x * 2.0, 0.0), lo, hi));
    sum += texture(sampler, clamp(texcoord0 + vec2(d.x, -d.y), lo, hi)) * 2.0;
    sum += texture(sampler, clamp(texcoord0 + vec2(0.0, -d.y * 2.0), lo, hi));
    sum += texture(sampler, clamp(texcoord0 + vec2(-d.x, -d.y), lo, hi)) * 2.0;
    fragColor = sum / 12.0;
}
)GLSL";

constexpr const char *kUnifiedGlassFrag = R"GLSL(#version 140
uniform sampler2D sampler;
uniform sampler2D blurSampler;
uniform vec2 extent;
uniform float radius, blur, refraction, thickness, transparency, tint, highlight, saturation, dark, opacity;
uniform float materialStyle; // 0 = classic Advanced bezel, 1 = True Liquid Glass
uniform float largeSurface;  // 1 = large surface hint (Spotlight / Control Center)
uniform float rimWidth, dispersion, edgeSoftness, bevelWidth, blendRadius, subCount;
uniform float pixelScale;
uniform float flipSdfY;
uniform vec4 sub0, sub1, sub2, sub3, subRadii;
in vec2 texcoord0;
out vec4 fragColor;

float sdRoundedBox(vec2 p, vec4 rect, float rad) {
    vec2 hs = max(rect.zw * 0.5, vec2(0.5));
    vec2 c = rect.xy + hs;
    float r = clamp(rad, 0.0, min(hs.x, hs.y));
    vec2 q = abs(p - c) - (hs - vec2(r));
    return length(max(q, vec2(0.0))) + min(max(q.x, q.y), 0.0) - r;
}

float sminPoly(float a, float b, float k) {
    if (k <= 0.001) return min(a, b);
    float h = max(k - abs(a - b), 0.0) / k;
    return min(a, b) - h * h * k * 0.25;
}

float evalSdf(vec2 p) {
    float d = sdRoundedBox(p, sub0, subRadii.x);
    if (subCount > 1.5 && sub1.z > 0.5 && sub1.w > 0.5) {
        d = sminPoly(d, sdRoundedBox(p, sub1, subRadii.y), min(blendRadius, min(sub1.z, sub1.w) * 0.65));
    }
    if (subCount > 2.5 && sub2.z > 0.5 && sub2.w > 0.5) {
        d = sminPoly(d, sdRoundedBox(p, sub2, subRadii.z), min(blendRadius, min(sub2.z, sub2.w) * 0.65));
    }
    if (subCount > 3.5 && sub3.z > 0.5 && sub3.w > 0.5) {
        d = sminPoly(d, sdRoundedBox(p, sub3, subRadii.w), min(blendRadius, min(sub3.z, sub3.w) * 0.65));
    }
    return d;
}

float circularLens(float inwardDist, float widthPx, float softPx) {
    float w = max(widthPx, 1.0);
    float x = 1.0 - clamp(inwardDist / w, 0.0, 1.0);
    float eps = clamp(softPx / w, 0.0005, 0.45);
    float hi = sqrt(1.0 + eps);
    float lo = sqrt(eps);
    return clamp((hi - sqrt(max(1.0 - x * x, 0.0) + eps)) / max(hi - lo, 0.0001), 0.0, 1.0);
}

vec3 sampleBackdrop(vec2 uv, float radiusPx) {
    vec2 cuv = clamp(uv, vec2(0.0015), vec2(0.9985));
    float frostMix = clamp(radiusPx / 1.5, 0.0, 1.0);
    if (frostMix <= 0.001) return texture(sampler, cuv).rgb;
    if (frostMix >= 0.999) return texture(blurSampler, cuv).rgb;
    return mix(texture(sampler, cuv).rgb, texture(blurSampler, cuv).rgb, frostMix);
}

void main() {
    float ps = max(pixelScale, 1.0);
    vec2 pLogical = vec2(texcoord0.x, mix(texcoord0.y, 1.0 - texcoord0.y, flipSdfY)) * extent;
    if (materialStyle < 0.5) {
        // Classic MacShell 0.2.0 Advanced Glass bezel shader backed by Dual-Kawase frosted pyramid
        vec2 shapeExtent = max(sub0.zw, vec2(1.0));
        vec2 q = pLogical - (sub0.xy + shapeExtent * 0.5);
        float r = min(radius, min(shapeExtent.x, shapeExtent.y) * 0.5);
        vec2 b = abs(q) - (shapeExtent * 0.5 - r);
        float sd = length(max(b, 0.0)) + min(max(b.x, b.y), 0.0) - r;
        if (sd * ps > 0.5) discard;
        vec2 g = length(max(b, 0.0)) > 0.001 ? normalize(max(b, 0.0)) * sign(q) : (b.x > b.y ? vec2(sign(q.x), 0.0) : vec2(0.0, sign(q.y)));
        float u = clamp(-sd / max(thickness * 1.45, 1.0), 0.0, 1.0);
        float om = 1.0 - u;
        float slope = min(7.0, om * om * om / pow(max(1.0 - pow(om, 4.0), 0.001), 0.75));
        vec3 n = normalize(vec3(g * slope, 1.0));
        vec3 rd = refract(vec3(0.0, 0.0, -1.0), n, 1.0 / 1.5);
        vec2 disp = rd.xy / max(-rd.z, 0.2) * thickness * 1.35 * refraction;
        vec2 dispUv = vec2(disp.x, mix(disp.y, -disp.y, flipSdfY));
        vec2 uv = clamp(texcoord0 + dispUv / extent, vec2(0.0015), vec2(0.9985));
        vec3 col = sampleBackdrop(uv, blur);
        float l = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = mix(vec3(l), col, saturation);
        float adapt = mix(0.78, 1.28, mix(1.0 - smoothstep(0.3, 0.8, l), smoothstep(0.3, 0.8, l), dark));
        col = mix(col, mix(vec3(1.0), vec3(0.09, 0.09, 0.1), dark), clamp((tint + (1.0 - transparency) * 0.65) * adapt, 0.0, 1.0));
        float edge = exp(-pow((-sd - 0.7) / 0.55, 2.0)) * 0.25 + exp(sd / 4.0) * 0.08;
        col += highlight * edge * (0.3 + 0.7 * abs(g.y));
        vec3 original = texture(sampler, texcoord0).rgb;
        fragColor = vec4(mix(original, clamp(col, 0.0, 1.0), opacity * clamp(0.5 - sd * ps, 0.0, 1.0)), 1.0);
        return;
    }

    // True Liquid Glass: analytical multi-shape SDF + regularized circular-lens refraction
    // + Dual-Kawase pre-blurred frosted backdrop + smooth optical outer-rim dispersion.
    vec2 p = pLogical;
    float sd = evalSdf(p);
    float sdPx = sd * ps;
    if (sdPx > 1.0) discard;
    float coverage = clamp(0.5 - sdPx, 0.0, 1.0);
    if (coverage <= 0.001) discard;

    float stepPx = 1.25 / ps;
    vec2 grad = vec2(
        evalSdf(p + vec2(stepPx, 0.0)) - evalSdf(p - vec2(stepPx, 0.0)),
        evalSdf(p + vec2(0.0, stepPx)) - evalSdf(p - vec2(0.0, stepPx))
    ) / (2.0 * stepPx);
    float gradLen = length(grad);
    vec2 outward = gradLen > 0.0005 ? (grad / gradLen) : vec2(0.0, -1.0);
    vec2 inward = -outward;
    vec2 inwardUv = vec2(inward.x, mix(inward.y, -inward.y, flipSdfY));
    float coherence = smoothstep(0.15, 0.85, gradLen);
    float distIn = max(-sd, 0.0);

    float lens = 0.5 * (
        circularLens(max(distIn - 0.25, 0.0), rimWidth, edgeSoftness) +
        circularLens(distIn + 0.25, rimWidth, edgeSoftness)
    );
    float maxShift = min(max(refraction, 0.0) * rimWidth * 0.45, rimWidth * 0.9);
    vec2 refractOff = inwardUv * (lens * coherence * maxShift) / extent;
    vec2 uvBase = clamp(texcoord0 + refractOff, vec2(0.0015), vec2(0.9985));

    float effBlur = blur * (0.80 + 0.35 * lens) + (largeSurface > 0.5 ? 0.0 : 0.0);
    vec3 col = sampleBackdrop(uvBase, effBlur);

    // Smooth optical chromatic dispersion sampled from frosted backdrop so sharp text never splits into jagged RGB noise
    float chromaProfile = circularLens(distIn, max(rimWidth * 0.55, 1.0), edgeSoftness);
    float edgeFade = smoothstep(0.0, 1.5, distIn);
    if (dispersion > 0.01 && chromaProfile > 0.005) {
        vec2 chromaOff = inwardUv * (chromaProfile * coherence * edgeFade * dispersion) / extent;
        float rShift = sampleBackdrop(uvBase + chromaOff, effBlur).r;
        float bShift = sampleBackdrop(uvBase - chromaOff, effBlur).b;
        float cMix = clamp(chromaProfile * edgeFade * 0.78, 0.0, 0.78);
        col.r = mix(col.r, rShift, cMix);
        col.b = mix(col.b, bShift, cMix);
    }

    float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
    col = mix(vec3(lum), col, saturation);
    float adapt = mix(0.80, 1.25, mix(1.0 - smoothstep(0.3, 0.8, lum), smoothstep(0.3, 0.8, lum), dark));
    vec3 tintCol = mix(vec3(1.0), vec3(0.08, 0.09, 0.11), dark);
    col = mix(col, tintCol, clamp((tint + (1.0 - transparency) * 0.6) * adapt, 0.0, 1.0));

    vec2 lightDir = normalize(vec2(-0.42, -0.91));
    float dirLight = max(dot(outward, lightDir), 0.0);
    float rim = exp(-distIn / 1.55) * coherence;
    float bw = max(bevelWidth, 1.0);
    float innerBand = exp(-pow((distIn - bw * 0.5) / max(bw * 0.45, 0.5), 2.0)) * coherence;
    vec3 specCol = mix(vec3(1.0, 1.0, 1.0), vec3(0.92, 0.96, 1.0), dark);
    col += specCol * highlight * (rim * (0.28 + 0.72 * dirLight) + innerBand * 0.18 * dirLight);

    vec3 original = texture(sampler, texcoord0).rgb;
    fragColor = vec4(mix(original, clamp(col, 0.0, 1.0), opacity * coverage), 1.0);
}
)GLSL";
} // namespace

class MacShellRefraction : public Effect, protected QDBusContext {
    Q_OBJECT
    Q_CLASSINFO("D-Bus Interface", "org.macshell.Refraction1")
    // Cache & Dual-Kawase pyramid passes must not inherit output-space clipping,
    // alpha blending, or active texture units. Restore all modified GL state.
    struct CacheStateGuard {
        GLboolean scissor=glIsEnabled(GL_SCISSOR_TEST);
        GLboolean blend=glIsEnabled(GL_BLEND);
        GLfloat clearColor[4];
        GLint viewport[4];
        GLint activeTex=GL_TEXTURE0;
        CacheStateGuard() {
            glGetFloatv(GL_COLOR_CLEAR_VALUE,clearColor);
            glGetIntegerv(GL_VIEWPORT,viewport);
            glGetIntegerv(GL_ACTIVE_TEXTURE,&activeTex);
            glDisable(GL_SCISSOR_TEST);
            glDisable(GL_BLEND);
            glActiveTexture(GL_TEXTURE0);
        }
        ~CacheStateGuard() {
            glActiveTexture(activeTex);
            glViewport(viewport[0],viewport[1],viewport[2],viewport[3]);
            glClearColor(clearColor[0],clearColor[1],clearColor[2],clearColor[3]);
            if(blend)glEnable(GL_BLEND);else glDisable(GL_BLEND);
            if(scissor)glEnable(GL_SCISSOR_TEST);else glDisable(GL_SCISSOR_TEST);
        }
    };
    // KWin's hardware-clipped texture render sets the scissor box per rect,
    // but does not enable the test. Without this, a partial foreground update
    // overwrites the entire glass quad while Qt repaints only damaged text.
    struct MaterialClipGuard {
        GLboolean enabled=glIsEnabled(GL_SCISSOR_TEST);
        GLint box[4];
        MaterialClipGuard() { glGetIntegerv(GL_SCISSOR_BOX,box);glEnable(GL_SCISSOR_TEST); }
        ~MaterialClipGuard() {
            glScissor(box[0],box[1],box[2],box[3]);
            if(enabled)glEnable(GL_SCISSOR_TEST);else glDisable(GL_SCISSOR_TEST);
        }
    };
    struct BlurPyramid {
        std::unique_ptr<GLTexture> half, quarter, eighth;
        std::unique_ptr<GLFramebuffer> fboHalf, fboQuarter, fboEighth;
        void reset() {
            fboEighth.reset(); fboQuarter.reset(); fboHalf.reset();
            eighth.reset(); quarter.reset(); half.reset();
        }
        qint64 bytes() const {
            qint64 b=0;
            for(const GLTexture *t:{half.get(),quarter.get(),eighth.get()})
                if(t) b+=qint64(t->size().width())*t->size().height()*4;
            return b;
        }
    };
    struct Surface {
        QString owner; uint pid=0; Rect window, local; QVariantMap options;
        std::unique_ptr<GLTexture> texture;
        std::unique_ptr<GLFramebuffer> fbo;
        BlurPyramid pyramid;
        std::unique_ptr<BackgroundEffectItem> damageItem;
        EffectWindow *boundWindow=nullptr;
        bool initialized=false;
        Rect global() const { return local.translated(window.topLeft()); }
    };
    std::map<QString, Surface> surfaces;
    std::unique_ptr<GLShader> shader, kawaseDownShader, kawaseUpShader;
    QDBusServiceWatcher watcher;
    qint64 frames=0, cpuNs=0;
    bool failed=false, busReady=false;
    const bool benchmark=qEnvironmentVariable("MACSHELL_REFRACTION_BENCHMARK")=="1";
    struct Query { GLuint id=0; bool pending=false; bool discard=false; };
    std::array<Query,16> queries{};
    std::vector<quint64> gpuSamples;
    bool gpuChecked=false, gpuSupported=false, gpuExt=false;
    QString gpuReason="Benchmark disabled or no GPU draw yet";
    struct PresentStats { QString name; qint64 last=0; std::vector<quint64> intervals; };
    std::map<RenderLoop *,PresentStats> presentations;
    static void sample(std::vector<quint64> &samples,quint64 ns) {
        if(samples.size()>=4096) samples.erase(samples.begin(),samples.begin()+1024);
        samples.push_back(ns);
    }
    static QVariantMap summary(const std::vector<quint64> &samples) {
        if(samples.empty()) return {{"samples",0}};
        auto sorted=samples;std::sort(sorted.begin(),sorted.end());
        const auto percentile=[&](double p){return sorted[size_t(std::ceil(p*sorted.size()))-1];};
        qint64 over20ms=0;
        for(auto v:sorted) if(v>20000000ULL) over20ms++;
        return {{"samples",int(samples.size())},{"meanNs",qulonglong(std::accumulate(samples.begin(),samples.end(),quint64(0))/samples.size())},{"p95Ns",qulonglong(percentile(.95))},{"p99Ns",qulonglong(percentile(.99))},{"over20msCount",over20ms}};
    }
    void watchPresentation(LogicalOutput *output) {
        if(!benchmark || !output || !output->backendOutput()) return;
        auto *loop=output->backendOutput()->renderLoop();
        if(!loop || presentations.contains(loop)) return;
        presentations[loop].name=output->name();
        connect(loop,&RenderLoop::framePresented,this,[this](RenderLoop *loop,std::chrono::nanoseconds timestamp,PresentationMode){
            auto &s=presentations[loop];const auto now=timestamp.count();
            if(s.last>0 && now>s.last) sample(s.intervals,quint64(now-s.last));
            s.last=now;
        });
        connect(loop,&QObject::destroyed,this,[this,loop]{presentations.erase(loop);});
    }
    Query *beginGpuTimer() {
        if(!benchmark)return nullptr;
        if(!gpuChecked){gpuChecked=true;gpuExt=epoxy_has_gl_extension("GL_EXT_disjoint_timer_query");gpuSupported=(!epoxy_is_desktop_gl()?gpuExt:epoxy_gl_version()>=33 || epoxy_has_gl_extension("GL_ARB_timer_query"));gpuReason=gpuSupported?"Available":"Timer-query extension unavailable in compositor GL context";}
        if(!gpuSupported)return nullptr;
        if(gpuExt){GLint disjoint=0;glGetIntegerv(GL_GPU_DISJOINT_EXT,&disjoint);if(disjoint){gpuSamples.clear();for(auto &q:queries)q.discard=true;gpuReason="Disjoint GPU timer event; affected samples discarded";}}
        for(auto &q:queries) if(q.pending) {
            GLuint ready=0;if(gpuExt)glGetQueryObjectuivEXT(q.id,GL_QUERY_RESULT_AVAILABLE,&ready);else glGetQueryObjectuiv(q.id,GL_QUERY_RESULT_AVAILABLE,&ready);
            if(ready){GLuint64 ns=0;if(gpuExt)glGetQueryObjectui64vEXT(q.id,GL_QUERY_RESULT,&ns);else glGetQueryObjectui64v(q.id,GL_QUERY_RESULT,&ns);if(!q.discard)sample(gpuSamples,ns);q.pending=false;q.discard=false;}
        }
        GLint active=0;if(gpuExt)glGetQueryivEXT(GL_TIME_ELAPSED,GL_CURRENT_QUERY,&active);else glGetQueryiv(GL_TIME_ELAPSED,GL_CURRENT_QUERY,&active);
        if(active)return nullptr;
        for(auto &q:queries) if(!q.pending) {
            if(!q.id){if(gpuExt)glGenQueriesEXT(1,&q.id);else glGenQueries(1,&q.id);}
            if(!q.id)return nullptr;
            if(gpuExt)glBeginQueryEXT(GL_TIME_ELAPSED,q.id);else glBeginQuery(GL_TIME_ELAPSED,q.id);return &q;
        }
        return nullptr;
    }
    void endGpuTimer(Query *query) {if(query){if(gpuExt)glEndQueryEXT(GL_TIME_ELAPSED);else glEndQuery(GL_TIME_ELAPSED);query->pending=true;}}

    static double value(const QVariantMap &m,const char *key,double fallback,double low,double high) {
        bool ok=false; double v=m.value(QString::fromLatin1(key),fallback).toDouble(&ok);
        return ok && std::isfinite(v) ? std::clamp(v,low,high) : fallback;
    }
    bool authenticate(uint pid) {
        if (!calledFromDBus() || !pid) return false;
        auto reply=QDBusConnection::sessionBus().interface()->servicePid(message().service());
        if (!reply.isValid()) return false;
        const uint caller=reply.value();
        QFile status(QStringLiteral("/proc/%1/status").arg(caller));
        if (!status.open(QIODevice::ReadOnly)) return false;
        uint parent=0;
        for (const auto &line:status.readAll().split('\n')) if(line.startsWith("PPid:")) parent=line.mid(5).trimmed().toUInt();
        const auto executable=QFileInfo(QStringLiteral("/proc/%1/exe").arg(pid)).symLinkTarget();
        const auto name=QFileInfo(executable).fileName();
        return (caller==pid || parent==pid) && (name=="quickshell" || name=="qs");
    }
    void fail() { failed=true; Q_EMIT AvailabilityChanged(false); }
    bool blocked() const {
        if (failed || effects->isScreenLocked() || effects->activeFullScreenEffect()) return true;
        const auto *w=effects->activeWindow();
        if(w && w->isVisible() && w->isOnCurrentDesktop() && w->isOnCurrentActivity() && w->isFullScreen()) return true;
        return false;
    }
    static bool validOutputScale(qreal scale) {
        return std::isfinite(double(scale)) && scale >= qreal(0.5) && scale <= qreal(4.0);
    }
    static bool approxFrameRect(const RectF &actual, const Rect &expected) {
        return std::abs(actual.x() - expected.x()) <= 1.5
            && std::abs(actual.y() - expected.y()) <= 1.5
            && std::abs(actual.width() - expected.width()) <= 1.5
            && std::abs(actual.height() - expected.height()) <= 1.5;
    }
    static bool approxFrameSize(const RectF &actual, const QSize &expected) {
        return std::abs(actual.width() - expected.width()) <= 1.5
            && std::abs(actual.height() - expected.height()) <= 1.5;
    }
    static Region mapDeviceClipToRenderTarget(const RenderViewport &viewport, const Region &deviceRegion, const Rect &logicalSurfaceRect) {
        const Region clippedDev = deviceRegion.intersected(viewport.mapToDeviceCoordinatesAligned(logicalSurfaceRect));
        Region out;
        for (const Rect &d : clippedDev.rects()) {
            if (d.isEmpty()) continue;
            const RectF logicalF = viewport.mapFromDeviceCoordinates(RectF(d));
            const Rect rtRect = viewport.mapToRenderTarget(logicalF).rounded();
            if (!rtRect.isEmpty()) out += rtRect;
        }
        return out;
    }
    EffectWindow *resolve(const Surface &s) const {
        EffectWindow *match=nullptr;
        for(auto *w:effects->stackingOrder()) {
            const QString title=s.options.value("windowTitle").toString();
            const bool geometryMatches=title.isEmpty() ? approxFrameRect(w->frameGeometry(),s.window) : (w->caption()==title && approxFrameSize(w->frameGeometry(),s.window.size()));
            const QString cls=w->windowClass();
            const bool knownClass=cls==QStringLiteral("quickshell quickshell")
                || cls==QStringLiteral("qs qs")
                || (!title.isEmpty() && (cls==QStringLiteral("quickshell org.quickshell") || cls==QStringLiteral("qs org.quickshell")));
            if(uint(w->pid())!=s.pid || !knownClass || !geometryMatches || !w->isVisible() || w->isLockScreen()) continue;
            if(!w->screen() || !validOutputScale(w->screen()->scale())) continue;
            if(match) return nullptr;
            match=w;
        }
        return match;
    }
    int reachPixels(const Surface &s) const {
        const bool tlg=value(s.options,"materialStyle",0,0,1)>=0.5;
        const double reach=tlg
            ? value(s.options,"blur",8,0,16)*2.5+value(s.options,"rimWidth",22,2,64)*1.15
            : value(s.options,"blur",8,0,16)*2.5+value(s.options,"thickness",18,0,48)*2.7;
        return qCeil(reach)+4;
    }
    static qint64 estimatedSurfaceBytes(const QSize &sz) {
        const auto area=[](int w,int h){return qint64(std::max(2,w))*std::max(2,h)*4;};
        return qint64(sz.width())*sz.height()*4
            + area((sz.width()+1)/2,(sz.height()+1)/2)
            + area((sz.width()+3)/4,(sz.height()+3)/4)
            + area((sz.width()+7)/8,(sz.height()+7)/8);
    }
    qint64 allocatedFboBytes() const {
        qint64 total=0;
        for(const auto &[id,s]:surfaces) {
            if(s.texture) total+=qint64(s.texture->size().width())*s.texture->size().height()*4;
            total+=s.pyramid.bytes();
        }
        return total;
    }
    void releaseTextures() {
        effects->makeOpenGLContextCurrent();
        for(auto &[id,s]:surfaces) {
            s.pyramid.reset(); s.fbo.reset(); s.texture.reset();
            s.damageItem.reset(); s.boundWindow=nullptr; s.initialized=false;
        }
        if(benchmark) for(auto &q:queries){if(q.id){if(gpuExt)glDeleteQueriesEXT(1,&q.id);else glDeleteQueries(1,&q.id);}q={};}
    }
    bool ensureShader() {
        if(shader && kawaseDownShader && kawaseUpShader) return true;
        if(!shader) shader=ShaderManager::instance()->generateCustomShader(ShaderTrait::MapTexture,{},QByteArray(kUnifiedGlassFrag));
        if(!kawaseDownShader) kawaseDownShader=ShaderManager::instance()->generateCustomShader(ShaderTrait::MapTexture,{},QByteArray(kKawaseDownFrag));
        if(!kawaseUpShader) kawaseUpShader=ShaderManager::instance()->generateCustomShader(ShaderTrait::MapTexture,{},QByteArray(kKawaseUpFrag));
        if(!shader || !kawaseDownShader || !kawaseUpShader){fail();qWarning()<<"MACSHELL_REFRACTION shader failure";return false;}
        return true;
    }
    static bool ensureLevel(std::unique_ptr<GLTexture> &tex,std::unique_ptr<GLFramebuffer> &fbo,GLenum format,const QSize &sz,OutputTransform transform) {
        if(!tex || tex->size()!=sz || tex->internalFormat()!=format) {
            fbo.reset();
            tex=GLTexture::allocate(format,sz);
            if(!tex) return false;
            tex->setFilter(GL_LINEAR);
            tex->setWrapMode(GL_CLAMP_TO_EDGE);
            fbo=std::make_unique<GLFramebuffer>(tex.get());
            if(!fbo->valid()) { fbo.reset(); tex.reset(); return false; }
        }
        tex->setContentTransform(transform);
        return true;
    }
    static void drawKawasePass(GLShader *passShader,GLTexture *srcTex,GLFramebuffer *dstFbo,float offsetVal) {
        const QSize dstSize=dstFbo->size();
        RenderTarget passRt(dstFbo);
        RenderViewport passVp(RectF(0,0,dstSize.width(),dstSize.height()),1.0,passRt,QPoint());
        GLFramebuffer::pushFramebuffer(dstFbo);
        glViewport(0,0,dstSize.width(),dstSize.height());
        ShaderBinder binder(passShader);
        passShader->setUniform(GLShader::Mat4Uniform::ModelViewProjectionMatrix,passVp.projectionMatrix());
        passShader->setUniform("sampler",0);
        passShader->setUniform("halfpixel",QVector2D(0.5f/float(std::max(1,srcTex->width())),0.5f/float(std::max(1,srcTex->height()))));
        passShader->setUniform("offset",offsetVal);
        glActiveTexture(GL_TEXTURE0);
        srcTex->bind();
        srcTex->render(QSizeF(dstSize.width(),dstSize.height()));
        srcTex->unbind();
        GLFramebuffer::popFramebuffer();
    }
    GLTexture *runBlurPyramid(GLTexture *srcTex,float blurRadiusPx,BlurPyramid &pyr,GLenum format) {
        if(!srcTex || blurRadiusPx<=0.15f) return srcTex;
        const QSize sz=srcTex->size();
        const QSize hSize(std::max(2,(sz.width()+1)/2),std::max(2,(sz.height()+1)/2));
        const QSize qSize(std::max(2,(sz.width()+3)/4),std::max(2,(sz.height()+3)/4));
        const QSize eSize(std::max(2,(sz.width()+7)/8),std::max(2,(sz.height()+7)/8));
        const OutputTransform tf=srcTex->contentTransform();
        if(!ensureLevel(pyr.half,pyr.fboHalf,format,hSize,tf) || !ensureLevel(pyr.quarter,pyr.fboQuarter,format,qSize,tf)) return nullptr;
        const bool useEighth=(blurRadiusPx>3.5f) && qSize.width()>=4 && qSize.height()>=4;
        if(useEighth && !ensureLevel(pyr.eighth,pyr.fboEighth,format,eSize,tf)) return nullptr;
        const float offsetVal=useEighth
            ? std::clamp(0.75f+(blurRadiusPx-3.5f)*0.085f,0.75f,1.75f)
            : std::clamp(0.45f+blurRadiusPx*0.28f,0.50f,1.45f);
        drawKawasePass(kawaseDownShader.get(),srcTex,pyr.fboHalf.get(),offsetVal);
        drawKawasePass(kawaseDownShader.get(),pyr.half.get(),pyr.fboQuarter.get(),offsetVal);
        if(useEighth) {
            drawKawasePass(kawaseDownShader.get(),pyr.quarter.get(),pyr.fboEighth.get(),offsetVal);
            drawKawasePass(kawaseUpShader.get(),pyr.eighth.get(),pyr.fboQuarter.get(),offsetVal);
        }
        drawKawasePass(kawaseUpShader.get(),pyr.quarter.get(),pyr.fboHalf.get(),offsetVal);
        return pyr.half.get();
    }
    void bindUniforms(const QSize &extentSize,const QVariantMap &m,qreal windowOpacity,qreal scale=1.0,const QPoint &subOffset=QPoint(),const QSize &logicalShapeSize=QSize(),bool flipSdfY=false) {
        const QSize shapeSize=(logicalShapeSize.isValid() && !logicalShapeSize.isEmpty()) ? logicalShapeSize : extentSize;
        shader->setUniform("extent",QVector2D(extentSize.width(),extentSize.height()));
        shader->setUniform("pixelScale",float(std::clamp(double(scale),0.5,4.0)));
        shader->setUniform("flipSdfY",flipSdfY?1.f:0.f);
        shader->setUniform("sampler",0);
        shader->setUniform("blurSampler",1);
        auto uniform=[&](const char *name,double fallback,double low,double high){shader->setUniform(name,float(value(m,name,fallback,low,high)));};
        const float defR=float(value(m,"radius",26,0,256));
        shader->setUniform("radius",defR);
        uniform("blur",8,0,16);uniform("refraction",1,0,2.5);uniform("thickness",18,0,48);
        uniform("transparency",.9,0,1);uniform("tint",.08,0,1);uniform("highlight",.6,0,1.5);uniform("saturation",1.1,0,2);
        shader->setUniform("dark",m.value("dark",true).toBool()?1.f:0.f);
        shader->setUniform("opacity",float(value(m,"opacity",1,0,1)*windowOpacity));
        const float style=float(value(m,"materialStyle",0,0,1));
        shader->setUniform("materialStyle",style);
        const bool fillSaver=value(m,"fillRateSaver",1,0,1)>=0.5;
        const bool autoLarge=(qint64(shapeSize.width())*shapeSize.height()>110000);
        const bool isLarge=m.value("largeSurface",false).toBool() || (fillSaver && autoLarge);
        shader->setUniform("largeSurface",isLarge?1.f:0.f);
        uniform("rimWidth",22,2,64);uniform("dispersion",.85,0,3);uniform("edgeSoftness",2,.25,16);
        uniform("bevelWidth",10,1,32);uniform("blendRadius",24,0,96);
        QVector4D subs[4]={QVector4D(float(subOffset.x()),float(subOffset.y()),float(shapeSize.width()),float(shapeSize.height())),QVector4D(0,0,0,0),QVector4D(0,0,0,0),QVector4D(0,0,0,0)};
        float radii[4]={defR,defR,defR,defR};
        int count=(style>=0.5f) ? std::clamp(int(std::lround(value(m,"subCount",1,1,4))),1,4) : 1;
        if(style>=0.5f && m.contains("sub0W")) {
            for(int i=0;i<count;++i){
                const QByteArray px=QByteArray("sub")+QByteArray::number(i);
                subs[i]=QVector4D(float(value(m,(px+"X").constData(),0,-4096,4096))+float(subOffset.x()),float(value(m,(px+"Y").constData(),0,-4096,4096))+float(subOffset.y()),
                    float(value(m,(px+"W").constData(),shapeSize.width(),0,8192)),float(value(m,(px+"H").constData(),shapeSize.height(),0,8192)));
                radii[i]=float(value(m,(px+"R").constData(),defR,0,256));
            }
        }
        shader->setUniform("sub0",subs[0]);shader->setUniform("sub1",subs[1]);shader->setUniform("sub2",subs[2]);shader->setUniform("sub3",subs[3]);
        shader->setUniform("subRadii",QVector4D(radii[0],radii[1],radii[2],radii[3]));
        shader->setUniform("subCount",float(count));
    }
public:
    static bool exactAbi() {
        QFile library(QStringLiteral(MACSHELL_KWIN_LIBRARY)), maps(QStringLiteral("/proc/self/maps"));
        if(!library.open(QIODevice::ReadOnly) || !maps.open(QIODevice::ReadOnly)) return false;
        struct stat disk; if(fstat(library.handle(),&disk)!=0) return false;
        bool mapped=false;
        for(const auto &line:maps.readAll().split('\n')) if(line.contains(MACSHELL_KWIN_LIBRARY)) {
            const auto fields=line.simplified().split(' ');
            if(line.contains("(deleted)") || fields.size()<6 || fields[4].toULongLong()!=qulonglong(disk.st_ino)) return false;
            mapped=true;
        }
        QCryptographicHash hash(QCryptographicHash::Sha256);
        return mapped && hash.addData(&library) && hash.result().toHex()==QByteArrayLiteral(MACSHELL_KWIN_SHA256);
    }
    static bool supported() {
        const auto args=QCoreApplication::arguments(); const int socket=args.indexOf("--socket");
        const bool nested=qEnvironmentVariable("MACSHELL_NESTED_REFRACTION")=="1" && socket>=0 && args.value(socket+1)=="macshell-refraction-nested" && (args.contains("--wayland-display") || args.contains("--virtual"));
        QFile gate(QStandardPaths::writableLocation(QStandardPaths::GenericConfigLocation)+"/macshell/advanced-renderer-enabled");
        const bool enabled=gate.open(QIODevice::ReadOnly) && gate.readAll().trimmed()=="KWin-6.8.3";
        return exactAbi() && effects->isOpenGLCompositing() && QCoreApplication::applicationVersion()==QStringLiteral("6.8.3") && (nested || enabled);
    }
    MacShellRefraction() : watcher(this) {
        if(benchmark) {
            for(auto *output:effects->screens()) watchPresentation(output);
            connect(effects,&EffectsHandler::screenAdded,this,&MacShellRefraction::watchPresentation);
        }
        auto bus=QDBusConnection::sessionBus();
        busReady=bus.registerService("org.macshell.Refraction") && bus.registerObject("/org/macshell/Refraction",this,QDBusConnection::ExportAllSlots|QDBusConnection::ExportAllSignals);
        watcher.setConnection(bus); watcher.setWatchMode(QDBusServiceWatcher::WatchForUnregistration);
        connect(&watcher,&QDBusServiceWatcher::serviceUnregistered,this,[this](const QString &owner){
            effects->makeOpenGLContextCurrent();
            for(auto it=surfaces.begin();it!=surfaces.end();) if(it->second.owner==owner){effects->addRepaint(it->second.global());it=surfaces.erase(it);}else ++it;
            watcher.removeWatchedService(owner);
        });
        connect(effects,&EffectsHandler::screenAboutToLock,this,[this]{releaseTextures();});
        connect(effects,&EffectsHandler::windowDeleted,this,[this](EffectWindow *w){
            effects->makeOpenGLContextCurrent();
            for(auto it=surfaces.begin();it!=surfaces.end();) if(it->second.boundWindow==w || (it->second.pid==uint(w->pid()) && it->second.window==w->frameGeometry().rounded())) it=surfaces.erase(it); else ++it;
        });
        qInfo()<<"MACSHELL_REFRACTION registration service"<<busReady;
    }
    ~MacShellRefraction() override {
        releaseTextures(); shader.reset(); kawaseDownShader.reset(); kawaseUpShader.reset();
        auto bus=QDBusConnection::sessionBus(); bus.unregisterObject("/org/macshell/Refraction"); bus.unregisterService("org.macshell.Refraction");
        effects->addRepaintFull();
        qInfo()<<"MACSHELL_REFRACTION frames"<<frames<<"cpu-submit-mean-us"<<(frames?cpuNs/frames/1000:0);
    }
    bool isActive() const override { return busReady && !surfaces.empty() && !blocked(); }
    int requestedEffectChainPosition() const override {return 20;}
Q_SIGNALS:
    void AvailabilityChanged(bool available);
public Q_SLOTS:
    void ResetBenchmarks() {
        if(!benchmark)return;
        gpuSamples.clear();for(auto &q:queries)q.discard=true;
        for(auto &[loop,s]:presentations){s.last=0;s.intervals.clear();}
        frames=0;cpuNs=0;
    }
    QVariantMap Status() const {
        QStringList activeRegions;
        if(!blocked()) for(const auto &[key,s]:surfaces) if(resolve(s)) activeRegions.append(key.mid(s.owner.size()+1));
        QVariantList outputStats, outputScales;
        for(const auto *scr:effects->screens()) if(scr) outputScales.append(QVariantMap{{"name",scr->name()},{"scale",double(scr->scale())}});
        for(const auto &[loop,p]:presentations) {auto stats=summary(p.intervals);stats.insert("output",p.name);outputStats.append(stats);}
        const auto gpu=summary(gpuSamples);
        return {{"supportedOutputScale",4.0},{"supportsFractionalScale",true},{"outputScales",outputScales},{"benchmarkEnabled",benchmark},{"gpuTimerSupported",gpuSupported},{"gpuTimerReason",gpuReason},{"gpuDrawSamples",gpu.value("samples")},{"gpuDrawMeanNs",gpu.value("meanNs",qulonglong(0))},{"gpuDrawP95Ns",gpu.value("p95Ns",qulonglong(0))},{"gpuDrawP99Ns",gpu.value("p99Ns",qulonglong(0))},{"allocatedFboBytes",allocatedFboBytes()},{"presentationIntervals",outputStats},{"available",busReady&&!failed},{"active",isActive()},{"protocol",1},{"kwinVersion","6.8.3"},{"supportsTrueLiquidGlass",true},{"blurPipeline","dual-kawase-v2"},{"registered",int(surfaces.size())},{"activeRegions",activeRegions},{"frames",frames},{"cpuSubmitMeanUs",frames?cpuNs/frames/1000:0},{"reason",failed?"GPU resource or shader failure":blocked()?"locked, fullscreen or compositor effect":"ready"}};
    }
    QVariantMap RunSelfTest() {
        QVariantMap out;
        if(qEnvironmentVariable("MACSHELL_NESTED_REFRACTION")!="1") { out["error"]="Nested test mode required"; return out; }
        effects->makeOpenGLContextCurrent();
        out["glRenderer"]=QString::fromLatin1(reinterpret_cast<const char *>(glGetString(GL_RENDERER)));
        if(!ensureShader()) { out["shaderCompiled"]=false; return out; }
        out["shaderCompiled"]=true;
        const int W=160, H=64;
        auto src=GLTexture::allocate(GL_RGBA8,QSize(W,H)), dst=GLTexture::allocate(GL_RGBA8,QSize(W,H));
        if(!src || !dst) { out["error"]="GLTexture allocate failed"; return out; }
        src->setFilter(GL_LINEAR); src->setWrapMode(GL_CLAMP_TO_EDGE);
        std::vector<unsigned char> stripe(W*H*4);
        for(int y=0;y<H;++y) for(int x=0;x<W;++x) {
            const bool band=((x/8)%2)==0, hline=(y%12)==0;
            const size_t idx=size_t(y*W+x)*4;
            stripe[idx]=hline?255:(band?230:25); stripe[idx+1]=hline?255:(band?60:120); stripe[idx+2]=hline?255:(band?65:225); stripe[idx+3]=255;
        }
        auto uploadSrc=[&](const std::vector<unsigned char> &buf) {
            src->bind(); glTexSubImage2D(GL_TEXTURE_2D,0,0,0,W,H,GL_RGBA,GL_UNSIGNED_BYTE,buf.data()); src->unbind();
        };
        uploadSrc(stripe);
        GLFramebuffer dstFbo(dst.get());
        BlurPyramid testPyr;
        auto renderCase=[&](const QVariantMap &opts,bool flipY,const Rect &clip) {
            const OutputTransform tf=flipY?OutputTransform::FlipY:OutputTransform::Normal;
            src->setContentTransform(tf);
            dst->setContentTransform(tf);
            GLTexture *blurTex=src.get();
            const float blurR=float(value(opts,"blur",0,0,16));
            {
                CacheStateGuard csPyr;
                if(blurR>0.15f) {
                    blurTex=runBlurPyramid(src.get(),blurR,testPyr,GL_RGBA8);
                    if(!blurTex) blurTex=src.get();
                }
            }
            RenderTarget rt(&dstFbo); RenderViewport vp(RectF(0,0,W,H),1.0,rt,QPoint());
            GLFramebuffer::pushFramebuffer(&dstFbo); CacheStateGuard cs;
            glViewport(0,0,W,H);
            glClearColor(1,0,1,1); glClear(GL_COLOR_BUFFER_BIT);
            ShaderBinder binder(shader.get());
            shader->setUniform(GLShader::Mat4Uniform::ModelViewProjectionMatrix,vp.projectionMatrix());
            bindUniforms(QSize(W,H),opts,1.0,1.0,QPoint(),QSize(),!flipY);
            glActiveTexture(GL_TEXTURE1); blurTex->bind();
            glActiveTexture(GL_TEXTURE0); src->bind();
            { MaterialClipGuard mc; src->render(vp.mapToRenderTarget(Region(clip)),QSize(W,H),true); }
            src->unbind();
            glActiveTexture(GL_TEXTURE1); blurTex->unbind();
            glActiveTexture(GL_TEXTURE0);
            std::vector<unsigned char> px(W*H*4); glReadPixels(0,0,W,H,GL_RGBA,GL_UNSIGNED_BYTE,px.data());
            GLFramebuffer::popFramebuffer(); return px;
        };
        auto isMag=[](const unsigned char *p){ return p[0]>240 && p[1]<15 && p[2]>240; };
        QVariantMap tlg0{{"materialStyle",1},{"radius",24},{"rimWidth",22},{"refraction",0.0},{"dispersion",0.0},{"blur",0.0},{"highlight",0.0},{"tint",0.0},{"transparency",1.0},{"saturation",1.0},{"dark",true}};
        QVariantMap tlg1=tlg0; tlg1["refraction"]=1.5;
        QVariantMap tlgDisp=tlg1; tlgDisp["dispersion"]=2.0;
        QVariantMap tlgLarge=tlgDisp; tlgLarge["largeSurface"]=true; tlgLarge["blur"]=8.0;
        auto p0=renderCase(tlg0,false,Rect(0,0,W,H)), p1=renderCase(tlg1,false,Rect(0,0,W,H)), pD=renderCase(tlgDisp,false,Rect(0,0,W,H)), pL=renderCase(tlgLarge,false,Rect(0,0,W,H));
        int refrPx=0, dispPx=0;
        for(int i=0;i<W*H;++i){
            if(std::abs(int(p0[4*i])-int(p1[4*i]))+std::abs(int(p0[4*i+1])-int(p1[4*i+1]))+std::abs(int(p0[4*i+2])-int(p1[4*i+2]))>12) refrPx++;
            if(std::abs((int(pD[4*i])-int(pD[4*i+2]))-(int(p1[4*i])-int(p1[4*i+2])))>10) dispPx++;
        }
        auto pFlip=renderCase(tlg1,true,Rect(40,16,40,32));
        int inFlip=0, leakFlip=0;
        for(int y=0;y<H;++y) for(int x=0;x<W;++x){
            const bool drawn=!isMag(&pFlip[(y*W+x)*4]), inBox=(x>=40&&x<80&&y>=16&&y<48);
            if(drawn&&inBox) inFlip++; if(drawn&&!inBox) leakFlip++;
        }

        // High-frequency 2px crisp stripe test: prove Dual-Kawase melts sharp edges into smooth frosted glass
        std::vector<unsigned char> hiFreq(W*H*4);
        for(int y=0;y<H;++y) for(int x=0;x<W;++x) {
            const unsigned char v=(((x/2)+(y/8))%2==0)?240:20;
            const size_t idx=size_t(y*W+x)*4;
            hiFreq[idx]=v; hiFreq[idx+1]=v; hiFreq[idx+2]=v; hiFreq[idx+3]=255;
        }
        uploadSrc(hiFreq);
        QVariantMap sharpOpts=tlg0; sharpOpts["blur"]=0.0;
        QVariantMap frostOpts=tlg0; frostOpts["blur"]=8.0;
        auto pxSharp=renderCase(sharpOpts,false,Rect(0,0,W,H));
        auto pxFrost=renderCase(frostOpts,false,Rect(0,0,W,H));
        auto interiorMad=[&](const std::vector<unsigned char> &buf) {
            long long sum=0; int cnt=0;
            for(int y=22;y<42;++y) for(int x=48;x<111;++x) {
                sum+=std::abs(int(buf[(y*W+x+1)*4])-int(buf[(y*W+x)*4]));
                cnt++;
            }
            return cnt?int(sum/cnt):999;
        };
        out["kawaseUnblurredInteriorMad"]=interiorMad(pxSharp);
        out["kawaseSmoothInteriorMad"]=interiorMad(pxFrost);

        // Orientation test: top-red / bottom-blue must remain top-red / bottom-blue in both Normal and FlipY
        std::vector<unsigned char> splitRB(W*H*4);
        for(int y=0;y<H;++y) for(int x=0;x<W;++x) {
            const bool lowY=(y<H/2);
            const size_t idx=size_t(y*W+x)*4;
            splitRB[idx]=lowY?235:30; splitRB[idx+1]=45; splitRB[idx+2]=lowY?30:235; splitRB[idx+3]=255;
        }
        uploadSrc(splitRB);
        auto rbNorm=renderCase(frostOpts,false,Rect(0,0,W,H));
        auto rbFlip=renderCase(frostOpts,true,Rect(0,0,W,H));
        const unsigned char *nLow=&rbNorm[(12*W+80)*4], *nHigh=&rbNorm[(52*W+80)*4];
        const unsigned char *fLow=&rbFlip[(12*W+80)*4], *fHigh=&rbFlip[(52*W+80)*4];
        out["kawaseOrientationPreserved"]=(int(nLow[0])>int(nLow[2])+80) && (int(nHigh[2])>int(nHigh[0])+80)
            && (int(fLow[0])>int(fLow[2])+80) && (int(fHigh[2])>int(fHigh[0])+80);

        out["tlgRefractionPixels"]=refrPx; out["tlgDispersionPixels"]=dispPx;
        out["tlgLargeSurfaceRendered"]=!isMag(&pL[(32*W+80)*4]);
        out["flipYClipInside"]=inFlip; out["flipYClipLeaked"]=leakFlip;

        // P0.4 Fractional HiDPI (1.25x, 1.5x, 2.0x) FlipY scissor & subRects morphing contracts
        auto testScaledContract=[&](double scaleVal, const Region &devClip, const QVariantMap &opts, int *insideOut, int *leakedOut, std::vector<unsigned char> *pixelsOut=nullptr) {
            const int dW=qCeil(W*scaleVal), dH=qCeil(H*scaleVal);
            auto sTex=GLTexture::allocate(GL_RGBA8,QSize(dW,dH)), dTex=GLTexture::allocate(GL_RGBA8,QSize(dW,dH));
            if(!sTex || !dTex) { *insideOut=-1; *leakedOut=999; return; }
            sTex->setFilter(GL_LINEAR); sTex->setWrapMode(GL_CLAMP_TO_EDGE);
            std::vector<unsigned char> buf(size_t(dW*dH)*4);
            for(int y=0;y<dH;++y) for(int x=0;x<dW;++x) {
                const size_t idx=size_t(y*dW+x)*4;
                buf[idx]=((x/10)%2==0)?230:35; buf[idx+1]=110; buf[idx+2]=215; buf[idx+3]=255;
            }
            sTex->bind(); glTexSubImage2D(GL_TEXTURE_2D,0,0,0,dW,dH,GL_RGBA,GL_UNSIGNED_BYTE,buf.data()); sTex->unbind();
            sTex->setContentTransform(OutputTransform::FlipY);
            dTex->setContentTransform(OutputTransform::FlipY);
            GLFramebuffer dFbo(dTex.get());
            BlurPyramid sPyr;
            GLTexture *bTex=sTex.get();
            const float bRad=float(value(opts,"blur",0,0,16))*float(scaleVal);
            { CacheStateGuard csP; if(bRad>0.15f) { bTex=runBlurPyramid(sTex.get(),bRad,sPyr,GL_RGBA8); if(!bTex) bTex=sTex.get(); } }
            const qreal originX=100.0, originY=200.0;
            const Rect logicalSurf(int(originX),int(originY),W,H);
            RenderTarget sRt(&dFbo); RenderViewport sVp(RectF(originX,originY,W,H),scaleVal,sRt,QPoint());
            GLFramebuffer::pushFramebuffer(&dFbo); CacheStateGuard cs;
            glViewport(0,0,dW,dH); glClearColor(1,0,1,1); glClear(GL_COLOR_BUFFER_BIT);
            ShaderBinder binder(shader.get());
            auto sProj=sVp.projectionMatrix();
            sProj.translate(float(logicalSurf.x()*scaleVal),float(logicalSurf.y()*scaleVal));
            shader->setUniform(GLShader::Mat4Uniform::ModelViewProjectionMatrix,sProj);
            bindUniforms(QSize(W,H),opts,1.0,scaleVal);
            glActiveTexture(GL_TEXTURE1); bTex->bind();
            glActiveTexture(GL_TEXTURE0); sTex->bind();
            const Region rtClip=mapDeviceClipToRenderTarget(sVp,devClip,logicalSurf);
            {
                MaterialClipGuard mc;
                sTex->render(rtClip,QSizeF(W*scaleVal,H*scaleVal),true);
            }
            sTex->unbind(); glActiveTexture(GL_TEXTURE1); bTex->unbind(); glActiveTexture(GL_TEXTURE0);
            std::vector<unsigned char> px(size_t(dW*dH)*4);
            glReadPixels(0,0,dW,dH,GL_RGBA,GL_UNSIGNED_BYTE,px.data());
            GLFramebuffer::popFramebuffer();
            int inside=0, leaked=0;
            for(int y=0;y<dH;++y) for(int x=0;x<dW;++x) {
                const bool drawn=!isMag(&px[size_t(y*dW+x)*4]);
                // Matches test.cpp:103 contract: render-target rect maps to glReadPixels (x, dH - 1 - y)
                const bool expected=rtClip.contains(QPoint(x, dH - 1 - y));
                if(drawn && expected) inside++;
                if(drawn && !expected) leaked++;
            }
            *insideOut=inside; *leakedOut=leaked;
            if(pixelsOut) *pixelsOut=std::move(px);
        };

        QVariantMap fullBoxOpts=tlg1; fullBoxOpts["radius"]=0; fullBoxOpts["blur"]=6.0;
        int in125=0, leak125=0, in150=0, leak150=0, in200=0, leak200=0;
        // Include off-grid 1-device-pixel damage strips at 1.25x (x=52 -> 41.6 logical) and 1.5x (x=53 -> 35.33 logical)
        Region clip125; clip125+=Rect(52,21,1,19); clip125+=Rect(60,20,45,35);
        Region clip150; clip150+=Rect(53,22,1,17); clip150+=Rect(70,24,50,36);
        Region clip200(Rect(80,32,80,64));
        testScaledContract(1.25,clip125,fullBoxOpts,&in125,&leak125);
        testScaledContract(1.5,clip150,fullBoxOpts,&in150,&leak150);
        testScaledContract(2.0,clip200,fullBoxOpts,&in200,&leak200);
        out["scale125FlipYClipInside"]=in125; out["scale125FlipYClipLeaked"]=leak125;
        out["scale150FlipYClipInside"]=in150; out["scale150FlipYClipLeaked"]=leak150;
        out["scale200FlipYClipInside"]=in200; out["scale200FlipYClipLeaked"]=leak200;

        // Analytical subRects morphing waist & outside-pill discard check at 1.25x and 2.0x
        QVariantMap morphOpts=tlg1;
        morphOpts["blur"]=6.0; morphOpts["blendRadius"]=16.0; morphOpts["subCount"]=2;
        morphOpts["sub0X"]=8.0; morphOpts["sub0Y"]=2.0; morphOpts["sub0W"]=44.0; morphOpts["sub0H"]=18.0; morphOpts["sub0R"]=6.0;
        morphOpts["sub1X"]=4.0; morphOpts["sub1Y"]=26.0; morphOpts["sub1W"]=148.0; morphOpts["sub1H"]=34.0; morphOpts["sub1R"]=12.0;
        auto checkMorphAtScale=[&](double sc) {
            const int dW=qCeil(W*sc), dH=qCeil(H*sc);
            int dummyIn=0, dummyLeak=0; std::vector<unsigned char> px;
            testScaledContract(sc,Region(Rect(0,0,dW,dH)),morphOpts,&dummyIn,&dummyLeak,&px);
            if(px.empty()) return false;
            auto drawnAtLogical=[&](double lx, double ly) {
                const int dx=std::clamp(int(lx*sc),0,dW-1);
                // In FlipY FBOs (see rbFlip above), logical y=0 maps to glReadPixels row 0
                const int dy=std::clamp(int(ly*sc),0,dH-1);
                return !isMag(&px[size_t(dy*dW+dx)*4]);
            };
            // Waist at logical (30, 23) between sub0 (bottom=20) and sub1 (top=26) must coalesce;
            // empty bar space at logical (120, 10) beside pill and above sub1 must be discarded.
            return drawnAtLogical(30.0, 23.0) && !drawnAtLogical(120.0, 10.0);
        };
        out["scale125SubRectsWaistRendered"]=checkMorphAtScale(1.25);
        out["scale200SubRectsWaistRendered"]=checkMorphAtScale(2.0);

        // Regression contracts: (1) Advanced Glass (materialStyle=0) ignores multi-subRects
        // so Spotlight results body is never clipped to sub0; (2) OutputTransform::Normal
        // (live KWin render() path) maps top-down subRects Y coordinates accurately.
        QVariantMap advMulti=morphOpts; advMulti["materialStyle"]=0;
        auto pxAdvMulti=renderCase(advMulti,false,Rect(0,0,W,H));
        // In Normal FBO, logical top y=10 -> glReadPixels row H-1-10, bottom y=50 -> row H-1-50
        out["advancedSubRectsNotClipped"]=!isMag(&pxAdvMulti[((H-1-50)*W+80)*4]);
        auto pxNormMorph=renderCase(morphOpts,false,Rect(0,0,W,H));
        const bool topLeftPill=!isMag(&pxNormMorph[((H-1-10)*W+25)*4]);
        const bool topRightEmpty=isMag(&pxNormMorph[((H-1-10)*W+120)*4]);
        const bool bottomRightBody=!isMag(&pxNormMorph[((H-1-45)*W+120)*4]);
        out["normalSubRectsTopDown"]=topLeftPill && topRightEmpty && bottomRightBody;

        // Non-integer fractional output overshoot check: 800x96 physical @ 1.5x -> logical 533.333x64.0
        // with a full-width 534x28 panel (ceil(800/1.5) == 534).
        bool overshootOk=false;
        {
            auto oSrc=GLTexture::allocate(GL_RGBA8,QSize(800,96)), oCap=GLTexture::allocate(GL_RGBA8,QSize(800,42));
            if(oSrc && oCap) {
                GLFramebuffer oSrcFbo(oSrc.get()), oCapFbo(oCap.get());
                if(oSrcFbo.valid() && oCapFbo.valid()) {
                    GLFramebuffer::pushFramebuffer(&oSrcFbo);
                    {
                        CacheStateGuard csO;
                        glViewport(0,0,800,96); glClearColor(0.2f,0.5f,0.8f,1.0f); glClear(GL_COLOR_BUFFER_BIT);
                        RenderTarget oRt(&oSrcFbo);
                        RenderViewport oVp(RectF(0,0,800.0/1.5,96.0/1.5),1.5,oRt,QPoint());
                        const Rect panelRect(0,0,534,28);
                        const RectF vpR=oVp.renderRect();
                        const int bx0=std::max(panelRect.left(),int(std::ceil(vpR.left())));
                        const int by0=std::max(panelRect.top(),int(std::ceil(vpR.top())));
                        const int bx1=std::min(panelRect.right(),int(std::floor(vpR.right())));
                        const int by1=std::min(panelRect.bottom(),int(std::floor(vpR.bottom())));
                        const Rect blitRect(QPoint(bx0,by0),QSize(std::max(0,bx1-bx0),std::max(0,by1-by0)));
                        overshootOk=!blitRect.isEmpty() && GLFramebuffer::currentFramebuffer()!=nullptr && oCapFbo.blitFromRenderTarget(oRt,oVp,blitRect,Rect(QPoint(0,0),oCap->size()));
                    }
                    GLFramebuffer::popFramebuffer();
                }
            }
        }
        out["fractionalOutputOvershootHandled"]=overshootOk;
        return out;
    }
    bool RegisterSurface(const QString &id,const QVariantMap &m) {
        const uint pid=m.value("pid").toUInt();
        if(id.isEmpty() || id.size()>128 || !authenticate(pid) || (surfaces.size()>=128 && !surfaces.contains(message().service()+":"+id))) return false;
        auto number=[&](const char *key){return value(m,key,0,-32768,32768);};
        Rect window(qRound(number("windowX")),qRound(number("windowY")),qRound(number("windowWidth")),qRound(number("windowHeight")));
        Rect local(qRound(number("x")),qRound(number("y")),qRound(number("width")),qRound(number("height")));
        if(window.isEmpty() || local.isEmpty() || !Rect(QPoint(0,0),window.size()).contains(local) || window.width()>8192 || window.height()>8192) { UnregisterSurface(id); return false; }
        const QString owner=message().service(),key=owner+":"+id;
        auto &s=surfaces[key]; effects->addRepaint(s.global());
        if(s.window!=window || s.local!=local || s.pid!=pid) s.initialized=false;
        s.owner=owner;s.pid=pid;s.window=window;s.local=local;s.options=m;
        watcher.addWatchedService(owner);effects->addRepaint(s.global());return resolve(s)!=nullptr;
    }
    void UnregisterSurface(const QString &id) {
        if(!calledFromDBus()) return;
        auto it=surfaces.find(message().service()+":"+id);if(it==surfaces.end())return;
        effects->addRepaint(it->second.global());effects->makeOpenGLContextCurrent();surfaces.erase(it);
    }
    void ClearSurfaces() {
        if(!calledFromDBus())return;
        const auto owner=message().service();effects->makeOpenGLContextCurrent();
        for(auto it=surfaces.begin();it!=surfaces.end();)if(it->second.owner==owner){effects->addRepaint(it->second.global());it=surfaces.erase(it);}else ++it;
    }
public:
    void prePaintScreen(ScreenPrePaintData &data) override {
        const bool inhibited=blocked();
        for(auto &[id,s]:surfaces) {
            auto *w=resolve(s);
            if(w!=s.boundWindow) {
                s.damageItem.reset();s.boundWindow=w;s.initialized=false;
                if(w) s.damageItem=std::make_unique<BackgroundEffectItem>(w->windowItem());
            }
            if(w) {
                const Rect currentFrame=w->frameGeometry().rounded();
                if(s.window!=currentFrame && (!s.options.value("windowTitle").toString().isEmpty() || approxFrameRect(w->frameGeometry(),s.window))) {
                    s.window=currentFrame; s.initialized=false;
                }
                s.damageItem->setEffectBoundingRect(RectF(s.local));
                s.damageItem->setPixelsToExpandRepaintsBelowOpaqueRegions(inhibited ? 0 : reachPixels(s));
            }
        }
        effects->prePaintScreen(data);
        // Transparent Quickshell layer-shell windows have an empty opaque region,
        // so BackgroundEffectItem alone expands 0 px. Whenever a surface is not yet
        // initialized or any repaint occurs inside its refraction+blur reach, expand
        // data.paint to the full surface rect so s.fbo always captures a 100% coherent
        // tear-free backdrop (0 extra cost when the region around the glass is idle).
        if(!inhibited) {
            for(auto &[id,s]:surfaces) {
                if(!resolve(s)) continue;
                const Rect g=s.global();
                const int r=reachPixels(s);
                if(!s.initialized || data.paint.intersects(g.adjusted(-r,-r,r,r))) {
                    data.paint+=g;
                }
            }
        }
    }
    bool drawWindow(const RenderTarget &target,const RenderViewport &viewport,EffectWindow *w,int mask,const Region &region,WindowPaintData &data) override {
        if(!blocked() && data.xScale()==1 && data.yScale()==1 && data.translation().isNull()) {
            for(auto &[id,s]:surfaces) if(resolve(s)==w && region.intersects(viewport.mapToDeviceCoordinatesAligned(s.global()))) render(target,viewport,s,region,data.opacity());
        }
        return effects->drawWindow(target,viewport,w,mask,region,data);
    }
    void render(const RenderTarget &target,const RenderViewport &viewport,Surface &s,const Region &region,qreal windowOpacity) {
        const auto rect=s.global();
        const qreal scale=viewport.scale();
        if(!validOutputScale(scale)) return;
        const RectF vpRect=viewport.renderRect();
        if(!vpRect.intersects(RectF(rect))) return;
        if(target.texture() && target.texture()->internalFormat()!=GL_RGBA8 && target.texture()->internalFormat()!=GL_RGB10_A2) { qWarning()<<"MACSHELL_REFRACTION unsupported target format"<<rect<<vpRect<<(target.texture()?target.texture()->internalFormat():0); fail(); return; }
        if(!vpRect.adjusted(-2.0,-2.0,2.0,2.0).contains(RectF(rect))) return;
        const int bx0=std::max(rect.left(),int(std::ceil(vpRect.left())));
        const int by0=std::max(rect.top(),int(std::ceil(vpRect.top())));
        const int bx1=std::min(rect.right(),int(std::floor(vpRect.right())));
        const int by1=std::min(rect.bottom(),int(std::floor(vpRect.bottom())));
        const Rect blitRect(QPoint(bx0,by0),QSize(std::max(0,bx1-bx0),std::max(0,by1-by0)));
        if(blitRect.isEmpty()) return;
        if(!effects->openglContext() || effects->openglContext()->isFailed()) { fail(); return; }
        QElapsedTimer timer;timer.start();
        if(!ensureShader()) return;
        const QSize size=viewport.mapToDeviceCoordinatesAligned(blitRect).size();
        if(size.width()<2 || size.height()<2 || size.width()>8192 || size.height()>8192 || qint64(size.width())*size.height()>16777216)return;
        const GLenum format=target.texture()?target.texture()->internalFormat():GL_RGBA8;
        const float blurRadius=float(value(s.options,"blur",8,0,16))*float(scale);
        GLTexture *blurredTex=nullptr;
        {
        CacheStateGuard state;
        if(!s.texture || s.texture->size()!=size || s.texture->internalFormat()!=format){
            qint64 total=estimatedSurfaceBytes(size);
            for(const auto &[id,other]:surfaces) if(&other!=&s) {
                if(other.texture) total+=qint64(other.texture->size().width())*other.texture->size().height()*4;
                total+=other.pyramid.bytes();
            }
            if(total>128*1024*1024) {fail();return;}
            s.pyramid.reset();s.fbo.reset();s.initialized=false;
            s.texture=GLTexture::allocate(format,size);
            if(!s.texture){fail();return;}
            s.texture->setFilter(GL_LINEAR);s.texture->setWrapMode(GL_CLAMP_TO_EDGE);
            s.fbo=std::make_unique<GLFramebuffer>(s.texture.get());
            if(!s.fbo->valid()){fail();return;}
            GLFramebuffer::pushFramebuffer(s.fbo.get());
            glClearColor(0,0,0,0);glClear(GL_COLOR_BUFFER_BIT);
            GLFramebuffer::popFramebuffer();
        }
        // Coherent full-surface backdrop blit (prePaintScreen guarantees rect is painted in target)
        const Rect destination(QPoint(0,0),size);
        if(!GLFramebuffer::currentFramebuffer() || !s.fbo->blitFromRenderTarget(target,viewport,blitRect,destination)) {fail();return;}
        s.initialized=true;
        blurredTex=runBlurPyramid(s.texture.get(),blurRadius,s.pyramid,format);
        if(!blurredTex) {fail();return;}
        }
        ShaderBinder binder(shader.get());auto projection=viewport.projectionMatrix();projection.translate(float(blitRect.x()*scale),float(blitRect.y()*scale));
        shader->setUniform(GLShader::Mat4Uniform::ModelViewProjectionMatrix,projection);
        bindUniforms(blitRect.size(),s.options,windowOpacity,scale,rect.topLeft()-blitRect.topLeft(),rect.size(),s.texture->contentTransform()!=OutputTransform::FlipY);
        glActiveTexture(GL_TEXTURE1);blurredTex->bind();
        glActiveTexture(GL_TEXTURE0);s.texture->bind();
        auto *gpuQuery=beginGpuTimer();
        {
        MaterialClipGuard clip;
        const Region clipRegion=mapDeviceClipToRenderTarget(viewport,region,blitRect);
        if(!clipRegion.isEmpty()) s.texture->render(clipRegion,QSizeF(blitRect.width()*scale,blitRect.height()*scale),true);
        }
        endGpuTimer(gpuQuery);
        s.texture->unbind();
        glActiveTexture(GL_TEXTURE1);blurredTex->unbind();
        glActiveTexture(GL_TEXTURE0);
        frames++;cpuNs+=timer.nsecsElapsed();
    }
};
KWIN_EFFECT_FACTORY_SUPPORTED(MacShellRefraction,"metadata.json",return MacShellRefraction::supported();)
}
#include "refraction.moc"
