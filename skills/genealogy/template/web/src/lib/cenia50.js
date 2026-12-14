// WGS 84 -> S-JTSK (EPSG:5514) coordinate transform and Leaflet map layers.
// Universal layers (OpenStreetMap + Esri World Imagery) are always available; Czech historical and cadastral layers
// (CENIA 1836–1954 S-JTSK WMS + ČÚZK orthophoto & cadastre) are enabled only when site config marks Czechia.

const D2R = Math.PI / 180;

/** Return true when Czech historical & cadastral map layers should be enabled for this website. */
export function isCzechMap(cfg = {}) {
  const country = String(cfg?.country ?? '').trim().toLowerCase();
  if (country === 'czechia' || country === 'czech republic') return true;
  return Array.isArray(cfg?.map_layers) && cfg.map_layers.includes('cz');
}

/** Convert WGS 84 (lat, lon in degrees) to S-JTSK [x, y] in metres (EPSG:5514, ~0.15 m accuracy). */
export function wgs84ToSjtsk(latDeg, lonDeg) {
  const B = latDeg * D2R;
  const L = lonDeg * D2R;
  const H = 300;
  const aW = 6378137.0;
  const fW = 1 / 298.257223563;
  const e2W = 2 * fW - fW * fW;
  const N = aW / Math.sqrt(1 - e2W * Math.sin(B) ** 2);
  const X1 = (N + H) * Math.cos(B) * Math.cos(L);
  const Y1 = (N + H) * Math.cos(B) * Math.sin(L);
  const Z1 = (N * (1 - e2W) + H) * Math.sin(B);

  const dx = -570.69;
  const dy = -85.69;
  const dz = -462.84;
  const wx = (4.99821 / 3600) * D2R;
  const wy = (1.58676 / 3600) * D2R;
  const wz = (5.2611 / 3600) * D2R;
  const m = -3.543e-6;
  const X2 = dx + (1 + m) * (X1 + wz * Y1 - wy * Z1);
  const Y2 = dy + (1 + m) * (-wz * X1 + Y1 + wx * Z1);
  const Z2 = dz + (1 + m) * (wy * X1 - wx * Y1 + Z1);

  const aB = 6377397.15508;
  const fB = 1 / 299.152812853;
  const e2B = 2 * fB - fB * fB;
  const eB = Math.sqrt(e2B);
  const p = Math.hypot(X2, Y2);
  let Bb = Math.atan2(Z2, p * (1 - e2B));
  for (let i = 0; i < 6; i++) {
    const Nb = aB / Math.sqrt(1 - e2B * Math.sin(Bb) ** 2);
    Bb = Math.atan2(Z2 + e2B * Nb * Math.sin(Bb), p);
  }
  const Lb = Math.atan2(Y2, X2) + (17 + 40 / 60) * D2R;

  const fi0 = 49.5 * D2R;
  const alpha = Math.sqrt(1 + (e2B / (1 - e2B)) * Math.cos(fi0) ** 4);
  const u0 = Math.asin(Math.sin(fi0) / alpha);
  const g = Math.pow((1 + eB * Math.sin(fi0)) / (1 - eB * Math.sin(fi0)), (alpha * eB) / 2);
  const k = (Math.tan(u0 / 2 + Math.PI / 4) * g) / Math.pow(Math.tan(fi0 / 2 + Math.PI / 4), alpha);
  const sinB = Math.sin(Bb);
  const u = 2 * (Math.atan((k * Math.pow(Math.tan(Bb / 2 + Math.PI / 4), alpha)) / Math.pow((1 + eB * sinB) / (1 - eB * sinB), (alpha * eB) / 2)) - Math.PI / 4);
  const dv = alpha * ((42 + 30 / 60) * D2R - Lb);
  const uq = (59 + 42 / 60 + 42.69689 / 3600) * D2R;
  const s = Math.asin(Math.sin(uq) * Math.sin(u) + Math.cos(uq) * Math.cos(u) * Math.cos(dv));
  const d = Math.asin((Math.cos(u) * Math.sin(dv)) / Math.cos(s));
  const s0 = 78.5 * D2R;
  const n = Math.sin(s0);
  const eps = n * d;
  const R = (aB * Math.sqrt(1 - e2B)) / (1 - e2B * Math.sin(fi0) ** 2);
  const ro0 = (0.9999 * R) / Math.tan(s0);
  const ro = ro0 * Math.pow(Math.tan(s0 / 2 + Math.PI / 4) / Math.tan(s / 2 + Math.PI / 4), n);
  return [-ro * Math.sin(eps), -ro * Math.cos(eps)];
}

/** Generic Leaflet GridLayer reprojecting an S-JTSK (EPSG:5514) WMS service onto Web Mercator canvas tiles. */
export function createSjtskWmsLayer(L, { url, layer, attribution, minZoom = 7, maxNativeZoom = 18 }) {
  const Layer = L.GridLayer.extend({
    createTile(coords, done) {
      const S = 256;
      const tile = document.createElement('canvas');
      tile.width = S;
      tile.height = S;

      if (!this._map || coords.z < minZoom) {
        setTimeout(() => done(null, tile), 0);
        return tile;
      }

      const z = coords.z;
      const toPt = (dx, dy) => {
        const ll = this._map.unproject(L.point((coords.x + dx) * S, (coords.y + dy) * S), z);
        return wgs84ToSjtsk(ll.lat, ll.lng);
      };
      const nw = toPt(0, 0);
      const ne = toPt(1, 0);
      const se = toPt(1, 1);
      const sw = toPt(0, 1);

      const xs = [nw[0], ne[0], se[0], sw[0]];
      const ys = [nw[1], ne[1], se[1], sw[1]];
      const minX = Math.min(...xs);
      const maxX = Math.max(...xs);
      const minY = Math.min(...ys);
      const maxY = Math.max(...ys);

      if (maxX < -925000 || minX > -400646 || maxY < -1444353 || minY > -920000) {
        setTimeout(() => done(null, tile), 0);
        return tile;
      }

      const padX = (maxX - minX) * 0.02;
      const padY = (maxY - minY) * 0.02;
      const bMinX = minX - padX;
      const bMaxX = maxX + padX;
      const bMinY = minY - padY;
      const bMaxY = maxY + padY;

      const W = 320;
      const H = Math.max(64, Math.min(640, Math.round((W * (bMaxY - bMinY)) / (bMaxX - bMinX))));

      const fullUrl =
        `${url}?SERVICE=WMS&VERSION=1.1.1&REQUEST=GetMap&LAYERS=${encodeURIComponent(layer)}&STYLES=` +
        `&SRS=EPSG:5514&BBOX=${bMinX.toFixed(2)},${bMinY.toFixed(2)},${bMaxX.toFixed(2)},${bMaxY.toFixed(2)}` +
        `&WIDTH=${W}&HEIGHT=${H}&FORMAT=image/jpeg`;

      const img = new Image();
      img.onload = () => {
        const ctx = tile.getContext('2d');
        if (ctx) {
          const toU = (x) => ((x - bMinX) / (bMaxX - bMinX)) * W;
          const toV = (y) => ((bMaxY - y) / (bMaxY - bMinY)) * H;
          const uNW = toU(nw[0]);
          const vNW = toV(nw[1]);
          const uNE = toU(ne[0]);
          const vNE = toV(ne[1]);
          const uSW = toU(sw[0]);
          const vSW = toV(sw[1]);

          const du1 = uNE - uNW;
          const dv1 = vNE - vNW;
          const du2 = uSW - uNW;
          const dv2 = vSW - vNW;
          const det = du1 * dv2 - du2 * dv1;
          if (Math.abs(det) > 1e-6) {
            const a = (S * dv2) / det;
            const c = (-S * du2) / det;
            const b = (-S * dv1) / det;
            const d = (S * du1) / det;
            const e = -(a * uNW + c * vNW);
            const f = -(b * uNW + d * vNW);
            ctx.setTransform(a, b, c, d, e, f);
            ctx.drawImage(img, 0, 0, W, H);
          }
        }
        done(null, tile);
      };
      img.onerror = () => done(null, tile);
      img.src = fullUrl;
      return tile;
    },
  });

  return new Layer({ minZoom, maxZoom: 19, maxNativeZoom, tileSize: 256, attribution });
}

export function createCenia50Layer(L) {
  return createSjtskWmsLayer(L, {
    url: 'https://gis.cenia.cz/mapcache/ortofotomapa_historicka/wms',
    layer: 'orto',
    maxNativeZoom: 18,
    attribution: 'Historical aerial imagery 1952–54 &copy; CENIA / GEODIS BRNO / VGHMÚř Dobruška / MoD CR',
  });
}

const CADASTRE_LABEL = 'Cadastral map (ČÚZK, zoom in)';

/**
 * Return base map layers and overlays for Leaflet.
 * Default (universal): OpenStreetMap + Esri World Imagery.
 * With `{ czech: true }`: adds CENIA 1836–52, 1876–80, 1953 aerial, ČÚZK aerial, and ČÚZK cadastral overlay.
 */
export function createMapLayers(L, { czech = false } = {}) {
  const osm = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19,
    referrerPolicy: 'strict-origin-when-cross-origin',
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  });
  const baseLayers = {
    'Map (OSM)': osm,
  };
  const overlays = {};

  if (czech) {
    baseLayers['2nd Military Survey (1836–52)'] = createSjtskWmsLayer(L, {
      url: 'https://gis.cenia.cz/mapcache/II_vojenske_mapovani/wms',
      layer: 'II_vojenske_mapovani',
      maxNativeZoom: 16,
      attribution: '2nd Military Survey (1836–1852) &copy; CENIA / Austrian State Archives / ÚAZK',
    });
    baseLayers['3rd Military Survey (1876–80)'] = createSjtskWmsLayer(L, {
      url: 'https://gis.cenia.cz/mapcache/III_vojenske_mapovani/wms',
      layer: 'III_vojenske_mapovani',
      maxNativeZoom: 15,
      attribution: '3rd Military Survey (1876–1880) &copy; CENIA / ÚAZK',
    });
    baseLayers['Aerial 1953 (CENIA)'] = createCenia50Layer(L);
    baseLayers['Aerial today (ČÚZK)'] = L.tileLayer('https://ags.cuzk.gov.cz/arcgis1/rest/services/ORTOFOTO_WM/MapServer/tile/{z}/{y}/{x}', {
      maxZoom: 20,
      maxNativeZoom: 19,
      attribution: 'Orthophoto &copy; ČÚZK',
    });

    const CadastreLayer = L.TileLayer.WMS.extend({
      createTile(coords, done) {
        if (coords.z < 15) {
          const empty = document.createElement('div');
          setTimeout(() => done(null, empty), 0);
          return empty;
        }
        return L.TileLayer.WMS.prototype.createTile.call(this, coords, done);
      },
    });
    overlays[CADASTRE_LABEL] = new CadastreLayer('https://services.cuzk.gov.cz/wms/local-km-wms.asp', {
      layers: 'KN',
      format: 'image/png',
      transparent: true,
      version: '1.1.1',
      maxZoom: 20,
      attribution: 'Cadastral map &copy; ČÚZK',
    });
  }

  baseLayers['Satellite (worldwide)'] = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
    maxZoom: 19,
    attribution: 'Tiles &copy; Esri',
  });

  return { defaultLayer: osm, baseLayers, overlays };
}

/** Show a subtle zoom-in prompt when the Czech cadastral overlay is toggled at low zoom. */
export function attachCadastreHint(map, overlays, L = window.L) {
  const cadastre = overlays?.[CADASTRE_LABEL];
  if (!cadastre) return;
  const note = document.createElement('div');
  note.className = 'fmap-zoom-note';
  note.hidden = true;
  const txt = document.createElement('span');
  txt.textContent = 'The cadastral map (parcel boundaries and house numbers) appears when zoomed in further.';
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.textContent = 'Zoom in';
  btn.addEventListener('click', (e) => {
    e.stopPropagation();
    map.setZoom(15);
  });
  note.append(txt, btn);
  if (L?.DomEvent) L.DomEvent.disableClickPropagation(note);
  map.getContainer().appendChild(note);

  const sync = () => {
    note.hidden = !(map.hasLayer(cadastre) && map.getZoom() < 15);
  };
  map.on('overlayadd overlayremove zoomend', sync);
  sync();
}
