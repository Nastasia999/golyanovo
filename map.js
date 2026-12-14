(() => {
  'use strict';

  const { themes, places, zones, mentalEdges } = window.atlas;
  const model = window.mapData;
  const viewport = document.querySelector('#map-viewport');
  const canvas = document.querySelector('#cartography');
  const context = canvas.getContext('2d');
  const markers = document.querySelector('#markers');
  const card = document.querySelector('#place-card');
  const filters = [...document.querySelectorAll('.filter')];
  const zoneList = document.querySelector('#zones');
  const toggle = document.querySelector('#show-zones');
  const mentalToggle = document.querySelector('#show-mental-edges');
  const mentalNote = document.querySelector('#mental-edges-note');
  const scaleBar = document.querySelector('#map-scale');
  const select = document.querySelector('#place-select');
  const longitudeFactor = Math.cos(55.83 * Math.PI / 180);
  const overview = [37.7954, 55.8290];
  const initial = [37.8022, 55.8206];

  const state = {
    size: [0, 0],
    center: initial.slice(),
    zoom: 1.65,
    topic: 'all',
    place: places.find((place) => place.id === 'pond'),
    zone: null,
  };

  const buttons = new Map();
  const zoneButtons = new Map();
  let scheduled = false;
  let pointer = null;

  function pixelsPerDegree() {
    const [width, height] = state.size;
    return Math.min(width / (.114 * longitudeFactor), height / .064) * state.zoom;
  }

  function project([lon, lat]) {
    const scale = pixelsPerDegree();
    return [
      state.size[0] / 2 + (lon - state.center[0]) * scale * longitudeFactor,
      state.size[1] / 2 - (lat - state.center[1]) * scale,
    ];
  }

  function drawPath(path, coords, closed) {
    coords.forEach((point, index) => {
      const xy = project(point);
      if (index === 0) path.moveTo(...xy);
      else path.lineTo(...xy);
    });
    if (closed) path.closePath();
  }

  function pathFor(shapes) {
    const path = new Path2D();
    for (const [type, coords] of shapes) {
      if (type === 'Polygon') {
        coords.forEach((ring) => drawPath(path, ring, true));
      } else {
        drawPath(path, coords, false);
      }
    }
    return path;
  }

  function fill(shapes, color) {
    context.fillStyle = color;
    context.fill(pathFor(shapes), 'evenodd');
  }

  function stroke(shapes, color, width, dash = []) {
    context.strokeStyle = color;
    context.lineWidth = width;
    context.setLineDash(dash);
    context.stroke(pathFor(shapes));
    context.setLineDash([]);
  }

  function label(lines, coordinates, color, size, weight, angle = 0) {
    const [x, y] = project(coordinates);
    context.save();
    context.translate(x, y);
    context.rotate(angle);
    context.font = weight + ' ' + size + 'px Oswald, "Arial Narrow", sans-serif';
    context.textAlign = 'center';
    context.textBaseline = 'middle';
    context.lineWidth = 2.5;
    context.strokeStyle = '#fbf9f4db';
    context.fillStyle = color;
    for (const [index, line] of lines.entries()) {
      const lineY = (index - (lines.length - 1) / 2) * (size + 3);
      context.strokeText(line, 0, lineY);
      context.fillText(line, 0, lineY);
    }
    context.restore();
  }

  function markerPosition(place) {
    const xy = project(place.coordinate);
    return [xy[0] + (place.offset?.[0] || 0), xy[1] + (place.offset?.[1] || 0)];
  }

  function visiblePlaces() {
    return state.topic === 'all' ? places : places.filter((place) => place.theme === state.topic);
  }

  function render() {
    scheduled = false;
    const [width, height] = state.size;
    if (!width || !height) return;
    context.clearRect(0, 0, width, height);
    context.lineCap = 'round';
    context.lineJoin = 'round';
    const { layers, boundary, roads } = model;
    const isDetailed = state.zoom > 2.1;

    fill(boundary, '#f1eadc');
    if (toggle.checked) {
      context.save();
      context.clip(pathFor(boundary), 'evenodd');
      for (const zone of zones) {
        const shape = [['Polygon', [zone.outline]]];
        fill(shape, zone.tone);
        if (state.zone === zone.id) stroke(shape, '#1c6b62', 1.75, [5, 4]);
      }
      context.restore();
    }
    fill(layers.green, '#78986765');
    fill(layers.building, '#64534438');
    fill(layers.sport, '#79a38585');
    fill(layers.water, '#70afba');
    stroke(layers.water, '#2f6f7e', 1);
    stroke(layers.path, '#fbf9f4', .95, [2, 2]);
    stroke(layers.local, '#fbf9f4dd', isDetailed ? 2 : 1.1);
    stroke(layers.main, '#998d7759', isDetailed ? 4.3 : 3.2);
    stroke(layers.main, '#fbf9f4', isDetailed ? 3.15 : 2.15);
    stroke(layers.artery, '#74675394', isDetailed ? 5.3 : 3.8);
    stroke(layers.artery, '#fbf9f4', isDetailed ? 4 : 2.75);
    stroke(layers.rail, '#5b675a', 1.25, [2, 3]);
    stroke(boundary, '#f3efe6', 3.75);
    stroke(boundary, '#2e4a35', 1.75, [5, 4]);

    if (state.topic === 'street') {
      const streetNames = new Set(visiblePlaces().flatMap((place) => place.roads || []));
      for (const name of streetNames) stroke(roads[name] || [], '#3d775985', 2.6);
    }
    for (const name of state.place.roads || []) stroke(roads[name] || [], '#2e4a35', 3.2);
    const boulevard = places.find((place) => place.id === 'boulevard');
    if (state.topic !== 'history') {
      stroke([['LineString', boulevard.line]], '#2f6f7e', 2.3);
    }
    if (mentalToggle.checked) {
      stroke(mentalEdges, '#fbf9f4', 6);
      stroke(mentalEdges, '#b4532e', 3.4, [10, 5]);
    }
    if (toggle.checked) {
      for (const zone of zones) {
        const [x, y] = project(zone.label);
        if (x > 65 && x < width - 65 && y > 16 && y < height - 22) {
          label(zone.mapLabel, zone.label, '#2e4a35', width > 580 ? 14 : 11, 600);
        }
      }
    }
    if (width > 550 || isDetailed) {
      label(['Байкальская'], [37.7914,55.81535], '#62574d', 11, 500, .12);
      label(['Камчатская'], [37.8202,55.83025], '#2e4a35', 11, 600);
      label(['Хабаровская'], [37.8273,55.82595], '#2e4a35', 11, 600, -1.45);
      label(['МКАД'], [37.8432,55.8168], '#62574d', 11, 600, -.99);
    }

    const shown = new Set(visiblePlaces());
    for (const [place, button] of buttons) {
      const xy = markerPosition(place);
      const onMap = xy[0] >= 15 && xy[0] <= width - 15 && xy[1] >= 15 && xy[1] <= height - 15;
      button.hidden = !shown.has(place) || !onMap;
      if (button.hidden) continue;
      button.style.left = xy[0] + 'px';
      button.style.top = xy[1] + 'px';
      if (place.offset) {
        const [x, y] = project(place.coordinate);
        context.beginPath();
        context.moveTo(x, y);
        context.lineTo(...xy);
        context.lineWidth = 1.5;
        context.strokeStyle = '#62574d';
        context.stroke();
      }
    }
    const metresPerPixel = 111320 / pixelsPerDegree();
    const distance = [25, 50, 100, 200, 500, 1000, 2000].find((value) => value / metresPerPixel >= 47) || 2000;
    scaleBar.style.width = Math.round(distance / metresPerPixel) + 'px';
    scaleBar.textContent = distance >= 1000 ? distance / 1000 + ' км' : distance + ' м';
  }

  function requestRender() {
    if (scheduled) return;
    scheduled = true;
    requestAnimationFrame(render);
  }

  function createPlacePhoto(photo) {
    const figure = document.createElement('figure');
    figure.className = 'place-photo';
    figure.classList.toggle('place-photo--portrait', Boolean(photo.portrait));
    const image = document.createElement('img');
    image.src = photo.src;
    image.alt = photo.alt;
    image.loading = 'lazy';
    image.decoding = 'async';
    const caption = document.createElement('figcaption');
    const original = document.createElement('a');
    original.href = photo.source;
    original.textContent = 'Фото ' + photo.credit;
    const license = document.createElement('a');
    license.href = photo.licenseUrl;
    license.textContent = photo.license;
    caption.append(original, ' · ', license);
    figure.append(image, caption);
    return figure;
  }

  function setCard(place) {
    card.className = 'place-card ' + place.theme;
    const meta = document.createElement('p');
    meta.className = 'eyebrow';
    meta.textContent = themes[place.theme];
    const title = document.createElement('h3');
    title.textContent = place.title;
    title.tabIndex = -1;
    const address = document.createElement('p');
    address.className = 'place-address';
    address.textContent = place.address;
    const story = document.createElement('p');
    story.className = 'place-text';
    story.textContent = place.text;
    const sources = place.sources.map(([label, url]) => {
      const link = document.createElement('a');
      link.className = 'place-source';
      link.href = url;
      link.textContent = label + ' ↗';
      return link;
    });
    const content = [meta, title, address];
    if (place.photo) content.push(createPlacePhoto(place.photo));
    card.replaceChildren(...content, story, ...sources);
    select.value = place.id;
  }

  function selectPlace(place, recenter = false) {
    state.place = place;
    const [x, y] = markerPosition(place);
    const [width, height] = state.size;
    if (recenter && (x < 32 || x > width - 32 || y < 32 || y > height - 32)) {
      state.center = place.coordinate.slice();
    }
    for (const [item, button] of buttons) {
      button.setAttribute('aria-pressed', String(item === place));
    }
    setCard(place);
    requestRender();
  }

  function refreshPlaces() {
    const options = visiblePlaces().map((place) => new Option(place.title, place.id));
    select.replaceChildren(...options);
    selectPlace(visiblePlaces().includes(state.place) ? state.place : visiblePlaces()[0], true);
  }

  function chooseZone(zone) {
    if (!toggle.checked) toggle.checked = true;
    state.zone = zone.id;
    state.center = zone.center.slice();
    state.zoom = zone.zoom;
    for (const [id, button] of zoneButtons) button.setAttribute('aria-pressed', String(id === zone.id));
    document.querySelector('#map').scrollIntoView({ block: 'start' });
    requestRender();
  }

  function pan(dx, dy) {
    const scale = pixelsPerDegree();
    state.center[0] = Math.max(37.728, Math.min(37.863, state.center[0] - dx / scale / longitudeFactor));
    state.center[1] = Math.max(55.790, Math.min(55.870, state.center[1] + dy / scale));
    requestRender();
  }

  function zoom(factor) {
    state.zoom = Math.max(.85, Math.min(7, state.zoom * factor));
    requestRender();
  }

  places.forEach((place, index) => {
    const marker = document.createElement('button');
    marker.type = 'button';
    marker.className = 'map-marker ' + place.theme;
    marker.textContent = index + 1;
    marker.setAttribute('aria-label', place.title);
    marker.addEventListener('click', () => selectPlace(place));
    markers.append(marker);
    buttons.set(place, marker);
  });

  for (const zone of zones) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'zone-card';
    button.style.setProperty('--zone', zone.tone);
    button.setAttribute('aria-pressed', 'false');
    const swatch = document.createElement('i');
    swatch.setAttribute('aria-hidden', 'true');
    const detail = document.createElement('small');
    detail.textContent = zone.detail;
    button.append(swatch, zone.title, detail);
    button.addEventListener('click', () => chooseZone(zone));
    zoneList.append(button);
    zoneButtons.set(zone.id, button);
  }

  for (const button of filters) {
    button.addEventListener('click', () => {
      state.topic = button.dataset.filter;
      for (const filter of filters) filter.setAttribute('aria-pressed', String(filter === button));
      refreshPlaces();
    });
  }
  select.addEventListener('change', () => selectPlace(places.find((place) => place.id === select.value), true));
  for (const link of document.querySelectorAll('a[data-place]')) {
    link.addEventListener('click', (event) => {
      const place = places.find(({ id }) => id === link.dataset.place);
      if (!place || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      if (!visiblePlaces().includes(place)) filters.find(({ dataset }) => dataset.filter === 'all').click();
      selectPlace(place, true);
      document.querySelector('#map').scrollIntoView({ block: 'start' });
      card.querySelector('h3').focus({ preventScroll: true });
    });
  }
  for (const [control, direction] of [['#prev-place', -1], ['#next-place', 1]]) {
    document.querySelector(control).addEventListener('click', () => {
      const entries = visiblePlaces();
      const target = (entries.indexOf(state.place) + direction + entries.length) % entries.length;
      selectPlace(entries[target], true);
    });
  }

  document.querySelector('[data-map-action=in]').addEventListener('click', () => zoom(1.38));
  document.querySelector('[data-map-action=out]').addEventListener('click', () => zoom(1 / 1.38));
  document.querySelector('[data-map-action=reset]').addEventListener('click', () => {
    state.center = overview.slice();
    state.zoom = 1;
    state.zone = null;
    for (const button of zoneButtons.values()) button.setAttribute('aria-pressed', 'false');
    requestRender();
  });
  toggle.addEventListener('change', requestRender);
  mentalToggle.addEventListener('change', () => {
    mentalNote.hidden = !mentalToggle.checked;
    requestRender();
  });

  viewport.tabIndex = 0;
  viewport.addEventListener('keydown', (event) => {
    if (event.target !== viewport) return;
    const movement = { ArrowLeft: [50, 0], ArrowRight: [-50, 0], ArrowUp: [0, 50], ArrowDown: [0, -50] };
    if (movement[event.key]) pan(...movement[event.key]);
    else if (event.key === '+' || event.key === '=') zoom(1.38);
    else if (event.key === '-') zoom(1 / 1.38);
    else return;
    event.preventDefault();
  });
  viewport.addEventListener('pointerdown', (event) => {
    if (!event.isPrimary || event.button !== 0 || event.target !== canvas) return;
    pointer = { id: event.pointerId, x: event.clientX, y: event.clientY };
    viewport.setPointerCapture(event.pointerId);
    viewport.classList.add('dragging');
  });
  viewport.addEventListener('pointermove', (event) => {
    if (pointer?.id !== event.pointerId) return;
    pan(event.clientX - pointer.x, event.clientY - pointer.y);
    pointer.x = event.clientX;
    pointer.y = event.clientY;
  });
  viewport.addEventListener('lostpointercapture', () => {
    pointer = null;
    viewport.classList.remove('dragging');
  });

  new ResizeObserver(() => {
    const { width, height } = viewport.getBoundingClientRect();
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    state.size = [width, height];
    requestRender();
  }).observe(viewport);
  document.fonts.ready.then(requestRender);
  refreshPlaces();
})();
