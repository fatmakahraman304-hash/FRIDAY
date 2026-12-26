/* What is drawn on the globe: earthquakes, aircraft, nature's events and the way between two places.
   The rows come from FRIDAY (core/world_live.py); this page asks no service itself. */
"use strict";
window.fridayLayers = (viewer, state) => {
  const C = Cesium, scene = viewer.scene, made = {}, rows = state.layers = {};
  const at = (r, h) => C.Cartesian3.fromDegrees(r.lon, r.lat, h || 0);
  const colour = (css, a) => C.Color.fromCssColorString(css).withAlpha(a === undefined ? 1 : a);
  const $ = id => document.getElementById(id);
  let trip, chosen, glide, last = 0;

  function icon(draw, size) {
    const c = document.createElement("canvas"); c.width = c.height = size;
    const g = c.getContext("2d"); g.scale(size / 32, size / 32); g.lineJoin = "round";
    draw(g); return c;
  }
  // Seen from above, nose to the north.
  const plane = icon(g => {
    g.beginPath(); g.moveTo(16, 2);
    [[18, 6], [18.4, 12], [30, 19.5], [30, 22], [18.2, 18.6], [17.6, 25.5], [21.4, 28.4], [21.4, 30], [16, 28.8]].forEach(p => g.lineTo(...p));
    [[10.6, 30], [10.6, 28.4], [14.4, 25.5], [13.8, 18.6], [2, 22], [2, 19.5], [13.6, 12], [14, 6]].forEach(p => g.lineTo(...p));
    g.closePath(); g.fillStyle = "#ffd24a"; g.strokeStyle = "#2a1500"; g.lineWidth = 1.6; g.stroke(); g.fill();
  }, 64);
  const dot = (fill, shape) => icon(g => {
    g.fillStyle = fill; g.strokeStyle = "#14060a"; g.lineWidth = 2; g.beginPath();
    if (shape === "flame") { g.moveTo(16, 2); g.bezierCurveTo(28, 13, 27, 30, 16, 30); g.bezierCurveTo(4, 30, 5, 17, 11, 13); g.bezierCurveTo(12, 17, 16, 14, 16, 2); }
    else if (shape === "peak") { g.moveTo(12, 6); g.lineTo(20, 6); g.lineTo(30, 28); g.lineTo(2, 28); g.closePath(); }
    else if (shape === "drop") { g.moveTo(16, 3); g.bezierCurveTo(30, 20, 25, 30, 16, 30); g.bezierCurveTo(7, 30, 2, 20, 16, 3); }
    else g.arc(16, 16, 10, 0, 7);
    g.stroke(); g.fill();
    if (shape === "swirl") { g.beginPath(); g.strokeStyle = "#04121c"; g.lineWidth = 3; g.arc(16, 16, 4, 0, 4.6); g.stroke(); }
  }, 48);
  const EVENT = {wildfires: dot("#ff6a1f", "flame"), severeStorms: dot("#38b6ff", "swirl"), volcanoes: dot("#ff3355", "peak"), floods: dot("#2f7bff", "drop"),
    seaLakeIce: dot("#4fd0ff", ""), other: dot("#c07bff", "")};

  function fresh(name, kind) {
    if (made[name]) scene.primitives.remove(made[name]);
    return made[name] = scene.primitives.add(kind);
  }
  const near = () => new C.NearFarScalar(3e5, 1, 1.6e7, .42);
  const DRAW = {
    quakes(list) {
      const c = fresh("quakes", new C.PointPrimitiveCollection()), now = Date.now() / 1000;
      // The strong ones last, so that they lie on top.
      [...list].sort((a, b) => a.size - b.size).forEach(q => {
        const age = (now - q.when) / 3600, css = age < 1 ? "#ff2f3f" : age < 6 ? "#ff7a1f" : "#ffc21f";
        c.add({position: at(q), pixelSize: Math.max(6, 3 * Math.pow(1.52, q.size - 1.2)), color: colour(css, .5),
          outlineColor: colour(css), outlineWidth: 2, id: {name: "quakes", row: q}});
      });
    },
    planes(list) {
      const c = fresh("planes", new C.BillboardCollection());
      list.forEach(p => c.add({position: at(p, p.alt), image: plane, imageId: "plane", width: 26, height: 26, rotation: -C.Math.toRadians(p.heading),
        alignedAxis: C.Cartesian3.UNIT_Z, scaleByDistance: near(), id: {name: "planes", row: p}}));
      last = Date.now();
      clearInterval(glide);
      // Between two answers each aircraft goes on along its heading; the whole Earth's ten thousand stand still.
      if (list.length <= 1500) glide = setInterval(() => {
        if (!state.active || !made.planes) return;
        const s = Math.min(60, (Date.now() - last) / 1000);
        for (let i = 0; i < c.length; i++) {
          const b = c.get(i), p = b.id.row, km = p.speed * s / 3600, a = C.Math.toRadians(p.heading);
          b.position = at({lat: Math.max(-89.9, Math.min(89.9, p.lat + km * Math.cos(a) / 111.2)), lon: p.lon + km * Math.sin(a) / (111.2 * Math.max(.05, Math.cos(C.Math.toRadians(p.lat))))}, p.alt);
        }
        scene.requestRender();
      }, 1000);
    },
    found(list) {
      const c = fresh("found", new C.PointPrimitiveCollection()), names = fresh("found-names", new C.LabelCollection());
      list.forEach((p, i) => { const id = {name: "found", row: p};
        c.add({position: at(p, 20), pixelSize: i ? 12 : 16, color: colour(i ? "#ff7a1f" : "#ff2f3f"), outlineColor: colour("#14060a"), outlineWidth: 3, disableDepthTestDistance: 4e6, id});
        if (i < 8) names.add({position: at(p, 20), text: p.title, font: "600 15px 'Bahnschrift','Segoe UI',sans-serif", fillColor: colour("#ffffff"), showBackground: true, backgroundColor: colour("#14060a", .85),
          backgroundPadding: new C.Cartesian2(7, 5), pixelOffset: new C.Cartesian2(0, -22), horizontalOrigin: C.HorizontalOrigin.CENTER, disableDepthTestDistance: 4e6, distanceDisplayCondition: new C.DistanceDisplayCondition(0, 3e4), id}); });
    },
    events(list) {
      const c = fresh("events", new C.BillboardCollection());
      list.forEach(e => { const kind = EVENT[e.kind] ? e.kind : "other";
        c.add({position: at(e), image: EVENT[kind], imageId: "event-" + kind, width: 22, height: 22, scaleByDistance: near(), id: {name: "events", row: e}}); });
    }
  };

  function card(row) {
    chosen = row && row.id;
    $("card").hidden = !row;
    if (row) { $("card").querySelector("h2").textContent = row.title; $("card").querySelector("p").textContent = row.lines.join("\n"); }
    state.card = row ? row.title : "";
  }
  function clearTrip() {
    if (trip) { scene.primitives.remove(trip.line); scene.primitives.remove(trip.ends); scene.primitives.remove(trip.names); trip = null; }
    $("trip").hidden = true; state.trip = "";
  }
  const pick = e => { const got = scene.pick(e, 12, 12); return got && got.id && got.id.row ? got.id : null; };
  const input = new C.ScreenSpaceEventHandler(scene.canvas);
  input.setInputAction(e => { const got = pick(e.position); card(got && got.row); scene.requestRender(); }, C.ScreenSpaceEventType.LEFT_CLICK);
  let looked = 0;
  input.setInputAction(e => { if (Date.now() - looked < 120) return; looked = Date.now();
    if (Object.keys(made).length) scene.canvas.style.cursor = pick(e.endPosition) ? "pointer" : ""; }, C.ScreenSpaceEventType.MOUSE_MOVE);

  return {
    show(name, list) {
      if (!DRAW[name]) return;
      DRAW[name](list); rows[name] = list.length;
      const again = chosen && list.find(r => r.id === chosen);
      if (again) card(again);
      scene.requestRender();
    },
    hide(name) {
      if (name === "planes") clearInterval(glide);
      if (made[name]) { scene.primitives.remove(made[name]); delete made[name]; }
      if (name === "found" && made["found-names"]) { scene.primitives.remove(made["found-names"]); delete made["found-names"]; }
      delete rows[name]; card(null); scene.requestRender();
    },
    route(r) {
      clearTrip();
      if (!r) { scene.requestRender(); return; }
      const line = r.points.map(p => C.Cartesian3.fromDegrees(p[0], p[1], 25)), ends = [line[0], line[line.length - 1]];
      trip = {line: scene.primitives.add(new C.PolylineCollection()), ends: scene.primitives.add(new C.PointPrimitiveCollection()), names: scene.primitives.add(new C.LabelCollection())};
      trip.line.add({positions: line, width: 9, material: C.Material.fromType("PolylineOutline", {color: colour("#ff7a1f"), outlineColor: colour("#2a0c04"), outlineWidth: 3})});
      ends.forEach((position, i) => {
        trip.ends.add({position, pixelSize: 15, color: colour(i ? "#ff2f3f" : "#ffd24a"), outlineColor: colour("#14060a"), outlineWidth: 3});
        trip.names.add({position, text: i ? r.end : r.start, font: "600 17px 'Bahnschrift','Segoe UI',sans-serif", fillColor: colour("#ffffff"), showBackground: true,
          backgroundColor: colour("#14060a", .88), backgroundPadding: new C.Cartesian2(9, 6), pixelOffset: new C.Cartesian2(0, -26), horizontalOrigin: C.HorizontalOrigin.CENTER,
          disableDepthTestDistance: 4e6, distanceDisplayCondition: new C.DistanceDisplayCondition(0, Math.max(4e4, 9 * r.metres))});
      });
      $("trip").querySelector("h2").textContent = r.start + " → " + r.end;
      $("far").textContent = r.far; $("long").textContent = r.long; $("how").textContent = r.how;
      $("trip").hidden = false; state.trip = r.start + " → " + r.end;
      const box = C.Rectangle.fromCartographicArray(r.points.map(p => C.Cartographic.fromDegrees(p[0], p[1])));
      const pad = Math.max(.0015, .28 * Math.max(box.width, box.height));
      box.west -= pad * 1.5; box.east += pad; box.south -= pad; box.north += pad;
      viewer.camera.flyTo({destination: box, duration: 1.6});
    },
    clear() { Object.keys(made).forEach(this.hide); clearTrip(); }
  };
};
