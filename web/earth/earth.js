/* Real WebGL globe, viewport-only imagery; no camera, geolocation or account. */
"use strict";
(() => {
  const readout = document.getElementById("readout");
  const state = window.earthState = {ready:false, rendered:false, tiles:0, images:0, mode:"holo", error:""};
  let viewer, layers, setMode, tint, mode = "holo", pending, desiredActive = true;
  const waiting = [];                       // what was asked before the globe was ready
  function applyActivity() {
    const active = desiredActive && !document.hidden;
    state.active = active;
    if (viewer) { viewer.useDefaultRenderLoop = active; if (active) { viewer.resize(); viewer.scene.requestRender(); } }
  }
  function fail(message) { state.error = message; readout.textContent = message + "\nÜstteki “Düz harita” düğmesi çalışır."; }
  window.fridayEarth = {
    goTo(point) {
      if (!point || ![point.lat,point.lon,point.height].every(Number.isFinite) || Math.abs(point.lat)>90 || Math.abs(point.lon)>180) return;
      pending = point;
      if (!viewer) return;
      viewer.camera.flyTo({destination:Cesium.Cartesian3.fromDegrees(point.lon,point.lat,Math.max(120,Math.min(24000000,point.height))),duration:1.35,orientation:{heading:0,pitch:-Math.PI/2,roll:0}});
    },
    setActive(active) {
      desiredActive = Boolean(active);
      applyActivity();
    },
    capture() { if(viewer){viewer.scene.requestRender();viewer.scene.render();return viewer.canvas.toDataURL("image/png");}return null; },
    // Earthquakes, aircraft, events and routes: web/earth/layers.js draws them.
    draw(what, ...args) {
      if (!layers) { waiting.push([what, args]); return; }
      if (what === "route" && args[0] && mode === "holo") setMode("street");
      layers[what](...args);
    },
    light(on) { state.light = Boolean(on); if (viewer) { viewer.scene.globe.enableLighting = state.light; viewer.scene.requestRender(); } },
    look(colours) {
      for (const [name, value] of Object.entries(colours)) document.documentElement.style.setProperty("--" + name, value);
      tint = colours.pri; if (viewer) viewer.scene.requestRender();
    },
    refresh() { if(viewer)viewer.scene.requestRender(); },
    centre() {
      if (!viewer) return null;
      const scene=viewer.scene, pixel=new Cesium.Cartesian2(scene.canvas.clientWidth/2,scene.canvas.clientHeight/2);
      const point=viewer.camera.pickEllipsoid(pixel,scene.globe.ellipsoid);
      if (!point) return null;
      const c=Cesium.Cartographic.fromCartesian(point);
      return {lat:Cesium.Math.toDegrees(c.latitude),lon:Cesium.Math.toDegrees(c.longitude),height:viewer.camera.positionCartographic.height};
    }
  };
  try {
    if (!window.Cesium) { fail("Dünya motoru indirilemedi. İnternet bağlantısını kontrol edin."); return; }
    Cesium.Ion.defaultAccessToken = "";
    viewer = new Cesium.Viewer("globe", {baseLayer:false,baseLayerPicker:false,geocoder:false,
      terrainProvider:new Cesium.EllipsoidTerrainProvider(),animation:false,timeline:false,
      navigationHelpButton:false,homeButton:false,sceneModePicker:false,fullscreenButton:false,
      infoBox:false,selectionIndicator:false,requestRenderMode:true,maximumRenderTimeChange:Infinity,
      msaaSamples:1,contextOptions:{webgl:{alpha:false}},skyBox:false});
    const scene=viewer.scene;
    viewer.targetFrameRate=30;
    viewer.resolutionScale=Math.min(1,1.5/(window.devicePixelRatio||1));
    scene.globe.maximumScreenSpaceError=2.6;          // a third fewer map pictures while it flies; the eye sees no difference
    scene.globe.tileCacheSize=100;
    scene.globe.enableLighting=false;
    scene.globe.baseColor=Cesium.Color.fromCssColorString("#1b1f24");
    scene.backgroundColor=Cesium.Color.fromCssColorString("#050409");
    scene.screenSpaceCameraController.minimumZoomDistance=120;
    scene.screenSpaceCameraController.maximumZoomDistance=42000000;
    scene.globe.showGroundAtmosphere=true;
    // Screen-space contours in the core's colour preserve the real projected geography. The map under them is grey, so
    // whatever has a strong colour of its own (an earthquake, an aircraft, a route) keeps it.
    // This stage is disabled for natural imagery and street labels.
    const hologram=scene.postProcessStages.add(new Cesium.PostProcessStage({
      name:"friday-holographic-contours",
      uniforms:{tint:()=>Cesium.Color.fromCssColorString(tint||"#ffb254")},
      fragmentShader:`uniform sampler2D colorTexture;
        uniform vec4 tint;
        in vec2 v_textureCoordinates;
        float lightAt(vec2 uv){return dot(texture(colorTexture,uv).rgb,vec3(.2126,.7152,.0722));}
        void main(){
          vec2 uv=v_textureCoordinates, px=1.0/vec2(textureSize(colorTexture,0));
          float light=lightAt(uv);
          float dx=lightAt(uv+vec2(px.x,0.))-lightAt(uv-vec2(px.x,0.));
          float dy=lightAt(uv+vec2(0.,px.y))-lightAt(uv-vec2(0.,px.y));
          float edge=clamp(length(vec2(dx,dy))*3.6,0.,1.);
          float body=smoothstep(.055,.60,light);
          vec3 glow=tint.rgb*tint.rgb;
          vec3 color=vec3(.020,.014,.024)+body*glow*.16+edge*glow*1.05;
          vec3 raw=texture(colorTexture,uv).rgb;
          float strong=max(raw.r,max(raw.g,raw.b))-min(raw.r,min(raw.g,raw.b));
          out_FragColor=vec4(mix(color,raw,smoothstep(.42,.58,strong)),1.);
        }`
    }));
    let layer, generation = 0;
    setMode = next => {
      if (!["holo","natural","street"].includes(next)) return;
      const currentGeneration = ++generation;
      mode=state.mode=next;
      hologram.enabled=next==="holo";
      state.images=0;
      if (layer) viewer.imageryLayers.remove(layer,true);
      const streets=next!=="natural";
      const service="https://services.arcgisonline.com/ArcGIS/rest/services/"+(streets?"World_Street_Map":"World_Imagery")+"/MapServer";
      // Some servers return HTTP 200 with a "Map data not yet available"
      // picture for levels without coverage. Discard it so Cesium keeps the
      // nearest valid ancestor image, rather than covering Earth in grey.
      const missing=new Cesium.DiscardMissingTileImagePolicy({
        missingImageUrl:service+"/tile/19/0/0",
        pixelsToCheck:[new Cesium.Cartesian2(0,0),new Cesium.Cartesian2(200,20),
          new Cesium.Cartesian2(20,200),new Cesium.Cartesian2(80,110),new Cesium.Cartesian2(160,130)]
      });
      const provider=new Cesium.UrlTemplateImageryProvider({
        url:streets?"https://services.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}":"https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        maximumLevel:19,tileDiscardPolicy:missing,tilingScheme:new Cesium.WebMercatorTilingScheme(),
        credit:new Cesium.Credit(streets?'Sources: Esri, HERE, Garmin, USGS, Intermap, INCREMENT P, NRCan, Esri Japan, METI, Esri China (Hong Kong), Esri Korea, Esri (Thailand), NGCC, (c) OpenStreetMap contributors, and the GIS User Community':'Tiles © Esri — Source: Esri, Vantor, Earthstar Geographics, and the GIS User Community',true)
      });
      const requestImage=provider.requestImage.bind(provider);
      provider.requestImage=(...args)=>{
        const request=requestImage(...args);
        return request && request.then(image=>{if(generation===currentGeneration)state.images++;return image;});
      };
      provider.errorEvent.addEventListener(()=>generation===currentGeneration&&fail("Harita görüntüleri alınamadı. Bağlantıyı veya başka bir görünümü deneyin."));
      layer=viewer.imageryLayers.addImageryProvider(provider);
      if(next==="holo") {layer.brightness=.78;layer.contrast=1.65;layer.saturation=0;layer.colorToAlpha=Cesium.Color.WHITE;layer.colorToAlphaThreshold=.16;}
      document.querySelectorAll("[data-mode]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.mode===next)));
      state.error="";
      scene.requestRender();
    };
    document.querySelectorAll("[data-mode]").forEach(b=>b.onclick=()=>setMode(b.dataset.mode));
    document.getElementById("home").onclick=()=>viewer.camera.flyTo({destination:Cesium.Cartesian3.fromDegrees(28,22,21000000),duration:1.2});
    document.getElementById("in").onclick=()=>{viewer.camera.zoomIn(viewer.camera.positionCartographic.height*.48);scene.requestRender();};
    document.getElementById("out").onclick=()=>{viewer.camera.zoomOut(viewer.camera.positionCartographic.height*.70);scene.requestRender();};
    document.getElementById("dimension").onclick=()=>{if(scene.mode===Cesium.SceneMode.SCENE3D) scene.morphTo2D(1);else scene.morphTo3D(1);};
    scene.globe.tileLoadProgressEvent.addEventListener(count=>{state.tiles=count;if(!count)scene.requestRender();});
    scene.postRender.addEventListener(()=>{state.rendered=true;state.frame=(state.frame||0)+1;state.sceneMode=scene.mode;state.height=viewer.camera.positionCartographic.height;
      if(!state.error)tell();});
    scene.renderError.addEventListener(()=>fail("3D çizim durdu. Ekran kartı veya WebGL desteğini kontrol edin."));
    viewer.camera.changed.addEventListener(()=>{
      if(!state.error)tell();
    });
    function tell(){
      const c=viewer.camera.positionCartographic, km=c.height/1000;
      const text=km>6000?"Sürükleyerek döndür, tekerlekle yaklaş, bir işarete tıkla":
        `${Cesium.Math.toDegrees(c.latitude).toFixed(3)}°, ${Cesium.Math.toDegrees(c.longitude).toFixed(3)}°  ·  ${km<10?km.toFixed(1).replace(".",","):Math.round(km)} km yukarıdan`;
      if(readout.textContent!==text)readout.textContent=text;
    }
    viewer.camera.percentageChanged=.015;
    setMode("holo");
    viewer.camera.setView({destination:Cesium.Cartesian3.fromDegrees(28,22,21000000)});
    if (window.fridayLayers) layers = window.fridayLayers(viewer, state);
    scene.globe.enableLighting = Boolean(state.light);
    state.ready=true;
    waiting.splice(0).forEach(([what, args]) => window.fridayEarth.draw(what, ...args));
    window.fridayEarth.setActive(desiredActive);
    if(pending)window.fridayEarth.goTo(pending);
    document.addEventListener("visibilitychange",applyActivity);
  } catch(error) { fail("3D dünya başlatılamadı: " + String(error.message||error).slice(0,160)); }
})();
