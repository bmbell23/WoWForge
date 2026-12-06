// 3D character model on the sheet: Wowhead's ZamModelViewer, loaded through our own
// /modelviewer proxy (wow.zamimg.com sends no CORS headers). Falls back to the flat render
// already inside #model3d when there is no model payload, no WebGL, or the viewer fails.
(() => {
  const el = document.getElementById("model3d");
  const dataEl = document.getElementById("model-data");
  if (!el || !dataEl) return;

  const VIEWER = "/modelviewer/classicplus/deployment/viewer/35ee72d/viewer.min.js";
  const STAGE_IMAGE = "/static/img/stage.png", STAGE_SIZE = 512;
  const fallbackHTML = el.innerHTML;
  const LOW_POWER = matchMedia("(pointer: coarse)").matches;

  let model;
  try { model = JSON.parse(dataEl.textContent); } catch { return; }
  if (!model || model.modelId == null) return;

  const webglAvailable = () => {
    try {
      const canvas = document.createElement("canvas");
      return !!(canvas.getContext("webgl2") || canvas.getContext("webgl"));
    } catch { return false; }
  };
  if (!webglAvailable()) return;

  const loadScript = (src) => new Promise((resolve, reject) => {
    const s = Object.assign(document.createElement("script"), { src, onload: resolve, onerror: () => reject(new Error("failed to load " + src)) });
    document.head.append(s);
  });

  let viewer = null, observer = null, resizeObs = null;

  function dispose() {
    observer?.disconnect();
    resizeObs?.disconnect();
    const v = viewer;
    viewer = observer = resizeObs = null;
    if (!v) return;
    try {
      const gl = v.renderer?.context;
      v.destroy();
      gl?.getExtension("WEBGL_lose_context")?.loseContext();
    } catch (err) {
      console.warn("3D viewer did not close cleanly", err);
    }
  }

  async function start() {
    if (!window.jQuery) await loadScript("/static/vendor/jquery-3.7.1.min.js");
    // What the viewer expects from the Wowhead environment
    const WH = (window.WH ??= {});
    WH.debug ??= () => {};
    WH.defaultAnimation ??= "Stand";
    WH.WebP ??= { getImageExtension: () => ".webp" };
    await loadScript(VIEWER);

    el.innerHTML = "";
    el.classList.add("live");
    // The viewer tiles the background at its native size; bgScale stretches it over the canvas.
    // Without a background, item glows render as dark squares.
    const bgScale = [1, 1];
    viewer = new window.ZamModelViewer({
      type: 2,
      contentPath: `${location.origin}/modelviewer/classicplus/`,
      container: window.jQuery(el),
      aspect: el.clientWidth / el.clientHeight,
      hd: false,
      items: model.items,
      models: { id: model.modelId, type: 16 },
      charCustomization: { options: model.customizations },
      background: "../../.." + STAGE_IMAGE,   // relative to contentPath
      bgScale,
    });
    const mine = viewer;

    // Nothing is drawn while the stage is offscreen; phones idle at ~30 fps.
    let visible = true, lastDraw = 0, fullSpeedUntil = 0;
    observer = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; });
    observer.observe(el);
    el.addEventListener("pointerdown", () => { fullSpeedUntil = Infinity; });
    for (const type of ["pointerup", "pointercancel"]) {
      el.addEventListener(type, () => { fullSpeedUntil = performance.now() + 500; });
    }
    const throttle = () => {
      if (viewer !== mine) return;
      const renderer = mine.renderer;
      if (!renderer) return requestAnimationFrame(throttle);
      const draw = renderer.draw.bind(renderer);
      renderer.draw = (time) => {
        if (!visible || !el.isConnected) return;
        const now = performance.now();
        if (LOW_POWER && now >= fullSpeedUntil && now - lastDraw < 30) return;
        lastDraw = now;
        draw(time);
      };
    };
    throttle();

    // Unarmed fighters: the viewer hides weapons until the sheath state is set (-1 = in hand).
    // Not with a two-hander (slot 17), which this setting would move.
    if (!model.items?.some(([slot]) => slot === 17)) {
      const unsheath = () => {
        if (viewer !== mine) return;
        const actor = mine.renderer?.actors?.[0];
        if (!actor?.setSheath || !actor.isLoaded?.()) return requestAnimationFrame(unsheath);
        actor.setSheath(-1, -1);
      };
      unsheath();
    }

    // Once the canvas exists: stretch the background to it, and pull the camera back a little
    const fit = () => {
      if (viewer !== mine) return;
      const canvas = el.querySelector("canvas");
      if (!canvas?.width || !mine.renderer) return requestAnimationFrame(fit);
      const sync = () => { bgScale[0] = STAGE_SIZE / canvas.width; bgScale[1] = STAGE_SIZE / canvas.height; };
      sync();
      resizeObs = new ResizeObserver(sync);
      resizeObs.observe(canvas);
      mine.renderer.zoom.target = -1;
    };
    fit();
  }

  start().catch((err) => {
    console.warn("3D model unavailable, showing the flat render", err);
    dispose();
    el.classList.remove("live");
    el.innerHTML = fallbackHTML;
  });
  window.addEventListener("pagehide", dispose);
})();
