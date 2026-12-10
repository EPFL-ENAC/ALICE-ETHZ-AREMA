import { type StyleSpecification, addProtocol, setWorkerUrl } from 'maplibre-gl';
import maplibreWorkerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
import { Protocol } from 'pmtiles';
import { baseUrl, cdnUrl } from '@/boot/api';

// maplibre-gl >= 6 loads its web worker from a URL next to its own module, which does not
// survive Vite's dependency pre-bundling. Point it at the worker explicitly, as documented
// in https://maplibre.org/maplibre-gl-js/docs/ (Vite section). Without this, every
// worker-backed source (GeoJSON, vector tiles) silently never loads.
setWorkerUrl(maplibreWorkerUrl);

const protocol = new Protocol();
addProtocol('pmtiles', protocol.tile);

const mapsUrl = `${cdnUrl}/arema/maps/2026-12-10T15:44`;

export interface Range {
  min: number;
  max: number;
}

// Continuous soil rasters, rendered with a stepped colormap that can be filtered by value range
// (initial filter defaults to the full range)
export const soilRasters: Record<
  string,
  Range & {
    file: string;
    step: number;
    color: [number, number, number];
    initial?: Range;
    percent?: boolean;
  }
> = {
  soil_cec: {
    file: 'cec_soil_4326_cog.tif',
    min: 0,
    max: 115,
    step: 1,
    color: [93, 64, 55],
    initial: { min: 20, max: 115 },
  },
  soil_fines: {
    file: 'Fines_Fraction_60_120_4326_cog.tif',
    percent: true,
    min: 0.1,
    max: 0.75,
    step: 0.01,
    color: [230, 74, 25],
  },
  soil_gravel: {
    file: 'True_gravel_mass_percent_60_100_filled_4326_cog.tif',
    percent: true,
    min: 0,
    max: 0.95,
    step: 0.01,
    color: [97, 97, 97],
  },
  soil_sand: {
    file: 'Sand_update_mass_percent_60_120_4326_cog.tif',
    percent: true,
    min: 0.05,
    max: 0.78,
    step: 0.01,
    color: [255, 160, 0],
  },
};

// Tiles URL of a soil raster: values outside the range fall in no colormap interval, so are transparent
export function soilTiles(id: string, range: Range, format = 'webp'): string {
  const { file, min, max, color } = soilRasters[id]!;
  const n = 10;
  const intervals = [];
  for (let i = 0; i < n; i++) {
    const from = Math.max(min + ((max - min) * i) / n, range.min);
    const to = Math.min(min + ((max - min) * (i + 1)) / n, range.max);
    if (from >= to) continue;
    const t = 0.2 + (0.8 * (i + 1)) / n; // from light to full color
    intervals.push([
      [from, to],
      [...color.map((c) => Math.round(255 + (c - 255) * t)), 255],
    ]);
  }
  return `${baseUrl}/cog/tiles/WebMercatorQuad/{z}/{x}/{y}.${format}?bidx=1&url=${mapsUrl}/raster/${file}&colormap=${encodeURIComponent(JSON.stringify(intervals))}`;
}

// Value of a soil raster at a position, null when nodata or outside of the raster bounds
export async function soilValue(id: string, lng: number, lat: number): Promise<number | null> {
  const { file } = soilRasters[id]!;
  const res = await fetch(
    `${baseUrl}/cog/point/${lng},${lat}?bidx=1&url=${mapsUrl}/raster/${file}`,
  );
  return res.ok ? (((await res.json()) as { values: (number | null)[] }).values[0] ?? null) : null;
}

// Intersection of the filtered soil rasters: a pixel is kept when it is visible (in range) in every one
export const soilIntersectColor: [number, number, number] = [106, 27, 154]; // quasar purple-8

export function soilIntersectTiles(ranges: Record<string, Range>): string {
  return `soilintersect://{z}/{x}/{y}?r=${encodeURIComponent(JSON.stringify(ranges))}`;
}

addProtocol('soilintersect', async ({ url }, abort) => {
  const [, z, x, y, r] = url.match(/^soilintersect:\/\/(\d+)\/(\d+)\/(\d+)\?r=(.*)$/)!;
  const ranges = JSON.parse(decodeURIComponent(r!)) as Record<string, Range>;
  // png, not webp: lossy alpha would blur the in/out of range mask
  const images = await Promise.all(
    Object.entries(ranges).map(async ([id, range]) => {
      const tile = soilTiles(id, range, 'png')
        .replace('{z}', z!)
        .replace('{x}', x!)
        .replace('{y}', y!);
      const res = await fetch(tile, { signal: abort.signal });
      return res.ok ? createImageBitmap(await res.blob()) : null; // outside of raster bounds
    }),
  );
  const size = 256;
  const canvas = new OffscreenCanvas(size, size);
  const ctx = canvas.getContext('2d', { willReadFrequently: true })!;
  const out = ctx.createImageData(size, size);
  if (images.length && images.every((img) => img)) {
    const alphas = images.map((img) => {
      ctx.clearRect(0, 0, size, size);
      ctx.drawImage(img!, 0, 0, size, size);
      return ctx.getImageData(0, 0, size, size).data;
    });
    for (let i = 3; i < out.data.length; i += 4) {
      if (alphas.every((a) => a[i]! > 0)) {
        out.data.set([...soilIntersectColor, 255], i - 3);
      }
    }
  }
  ctx.putImageData(out, 0, 0);
  return { data: await (await canvas.convertToBlob()).arrayBuffer() };
});

export const style: StyleSpecification = {
  version: 8,
  sources: {
    osm: {
      type: 'raster',
      tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
      tileSize: 256,
      minzoom: 0,
      maxzoom: 20,
    },
    hartgestein: {
      type: 'vector',
      url: `pmtiles://${mapsUrl}/geojson/Hartgestein.pmtiles`,
    },
    hartgestein_fr: {
      type: 'vector',
      url: `pmtiles://${mapsUrl}/geojson/HartgesteinFR.pmtiles`,
    },
    kalkstein: {
      type: 'vector',
      url: `pmtiles://${mapsUrl}/geojson/Kalkstein.pmtiles`,
    },
    kalkstein_fr: {
      type: 'vector',
      url: `pmtiles://${mapsUrl}/geojson/KalksteinFR.pmtiles`,
    },
    konglomerat: {
      type: 'vector',
      url: `pmtiles://${mapsUrl}/geojson/Konglomerat.pmtiles`,
    },
    sandstein: {
      type: 'vector',
      url: `pmtiles://${mapsUrl}/geojson/Sandstein.pmtiles`,
    },
    sandstein_fr: {
      type: 'vector',
      url: `pmtiles://${mapsUrl}/geojson/SandsteinFR.pmtiles`,
    },
    vulkanisch: {
      type: 'vector',
      url: `pmtiles://${mapsUrl}/geojson/Vulkanisch.pmtiles`,
    },
    vulkanisch_fr: {
      type: 'vector',
      url: `pmtiles://${mapsUrl}/geojson/VulkanischFR.pmtiles`,
    },
    stroh: {
      type: 'vector',
      url: `pmtiles://${mapsUrl}/geojson/Stroh_2025.pmtiles`,
    },
    stroh_eu: {
      type: 'vector',
      url: `pmtiles://${mapsUrl}/geojson/listStraw_EU_4326_2026.pmtiles`,
    },
    hemp: {
      type: 'vector',
      url: `pmtiles://${mapsUrl}/geojson/Hanf_2025.pmtiles`,
    },
    hemp_eu: {
      type: 'vector',
      url: `pmtiles://${mapsUrl}/geojson/listHemp_EU_4326_2026.pmtiles`,
    },
    flax: {
      type: 'vector',
      url: `pmtiles://${mapsUrl}/geojson/Flax_2025.pmtiles`,
    },
    flax_eu: {
      type: 'vector',
      url: `pmtiles://${mapsUrl}/geojson/listFlax_EU_4326_2026.pmtiles`,
    },
    sheep: {
      type: 'vector',
      url: `pmtiles://${mapsUrl}/geojson/Schafe_4326_2026-04-13.pmtiles`,
    },
    woods: {
      type: 'raster',
      tiles: [
        `${baseUrl}/cog/tiles/WebMercatorQuad/{z}/{x}/{y}.webp?rescale=1,255&nodata=255&colormap_name=algae&bidx=1&url=${mapsUrl}/raster/Wald_nodata_4326_cog.tif`,
      ],
      tileSize: 256,
    },
    woods_fr: {
      type: 'raster',
      tiles: [
        `${baseUrl}/cog/tiles/WebMercatorQuad/{z}/{x}/{y}.webp?rescale=1,255&nodata=255&colormap_name=algae&bidx=1&url=${mapsUrl}/raster/Foret_FR_4326_cog.tif`,
      ],
      tileSize: 256,
    },
    // ramming_earth: {
    //   type: 'raster',
    //   tiles: [
    //     `${baseUrl}/cog/tiles/WebMercatorQuad/{z}/{x}/{y}.webp?rescale=0,254&colormap_name=reds_r&bidx=1&url=${mapsUrl}/raster/Stampflehm_2056_30-60_Clay_CEC_v10_4326_cog.tif`,
    //   ],
    //   tileSize: 256,
    // },
    // adobe_earth: {
    //   type: 'raster',
    //   tiles: [
    //     `${baseUrl}/cog/tiles/WebMercatorQuad/{z}/{x}/{y}.webp?rescale=0,254&colormap_name=rdpu_r&bidx=1&url=${mapsUrl}/raster/Torchis_2056_30-60_Clay_CEC_v2_4326_cog.tif`,
    //   ],
    //   tileSize: 256,
    // },
    ...Object.fromEntries(
      Object.entries(soilRasters).map(([id, r]) => [
        id,
        { type: 'raster', tiles: [soilTiles(id, r.initial ?? r)], tileSize: 256 } as const,
      ]),
    ),
    soil_intersect: { type: 'raster', tiles: [soilIntersectTiles({})], tileSize: 256 },
    reynoutria_japonica: {
      type: 'vector',
      url: `pmtiles://${mapsUrl}/geojson/Reynoutria_Japonica_2026_2025.pmtiles`,
    },
    demolition: {
      type: 'vector',
      url: `pmtiles://${mapsUrl}/geojson/Abriss_4326_2025.pmtiles`,
    },
  },
  glyphs: 'https://orangemug.github.io/font-glyphs/glyphs/{fontstack}/{range}.pbf',
  layers: [
    {
      id: 'light',
      type: 'raster',
      source: 'osm',
      paint: {
        'raster-saturation': -0.9,
        'raster-brightness-min': 0.2,
      },
    },
    {
      id: 'hartgestein',
      type: 'fill',
      source: 'hartgestein',
      'source-layer': 'Hartgestein',
      paint: {
        'fill-color': 'rgb(25, 118, 210)',
        'fill-opacity': 0.5,
      },
      layout: {
        visibility: 'none',
      },
    },
    {
      id: 'hartgestein-fr',
      type: 'fill',
      source: 'hartgestein_fr',
      'source-layer': 'HartgesteinFR',
      paint: {
        'fill-color': 'rgb(25, 118, 210)',
        'fill-opacity': 0.5,
      },
      layout: {
        visibility: 'none',
      },
    },
    {
      id: 'kalkstein',
      type: 'fill',
      source: 'kalkstein',
      'source-layer': 'Kalkstein',
      paint: {
        'fill-color': 'rgb(84, 110, 122)',
        'fill-opacity': 0.5,
      },
      layout: {
        visibility: 'none',
      },
    },
    {
      id: 'kalkstein-fr',
      type: 'fill',
      source: 'kalkstein_fr',
      'source-layer': 'KalksteinFR',
      paint: {
        'fill-color': 'rgb(84, 110, 122)',
        'fill-opacity': 0.5,
      },
      layout: {
        visibility: 'none',
      },
    },
    {
      id: 'konglomerat',
      type: 'fill',
      source: 'konglomerat',
      'source-layer': 'Konglomerat',
      paint: {
        'fill-color': 'rgb(85, 139, 47)',
        'fill-opacity': 0.5,
      },
      layout: {
        visibility: 'none',
      },
    },
    {
      id: 'sandstein',
      type: 'fill',
      source: 'sandstein',
      'source-layer': 'Sandstein',
      paint: {
        'fill-color': 'rgb(251, 192, 45)',
        'fill-opacity': 0.5,
      },
      layout: {
        visibility: 'none',
      },
    },
    {
      id: 'sandstein-fr',
      type: 'fill',
      source: 'sandstein_fr',
      'source-layer': 'SandsteinFR',
      paint: {
        'fill-color': 'rgb(251, 192, 45)',
        'fill-opacity': 0.5,
      },
      layout: {
        visibility: 'none',
      },
    },
    {
      id: 'vulkanisch',
      type: 'fill',
      source: 'vulkanisch',
      'source-layer': 'Vulkanisch',
      paint: {
        'fill-color': 'rgb(216, 27, 96)',
        'fill-opacity': 0.5,
      },
      layout: {
        visibility: 'none',
      },
    },
    {
      id: 'vulkanisch-fr',
      type: 'fill',
      source: 'vulkanisch_fr',
      'source-layer': 'VulkanischFR',
      paint: {
        'fill-color': 'rgb(216, 27, 96)',
        'fill-opacity': 0.5,
      },
      layout: {
        visibility: 'none',
      },
    },
    {
      id: 'stroh',
      type: 'circle',
      source: 'stroh',
      'source-layer': 'Stroh_2025',
      paint: {
        'circle-color': 'rgb(255, 145, 0)',
        'circle-opacity': 0.5,
        'circle-radius': [
          'interpolate',
          ['linear'],
          ['zoom'],
          1,
          1,
          10,
          2,
          16,
          [
            'interpolate',
            ['linear'],
            ['get', 'flaeche_ha'],
            0.005,
            1,
            0.01,
            2,
            0.1,
            5,
            1,
            10,
            2,
            20,
            3,
            30,
          ],
        ],
      },
      layout: {
        visibility: 'none',
      },
    },
    {
      id: 'stroh-eu',
      type: 'circle',
      source: 'stroh_eu',
      'source-layer': 'listStraw_EU_4326_2026',
      paint: {
        'circle-color': 'rgb(255, 145, 0)',
        'circle-opacity': 0.5,
        'circle-radius': [
          'interpolate',
          ['linear'],
          ['zoom'],
          1,
          1,
          10,
          2,
          16,
          [
            'interpolate',
            ['linear'],
            ['get', 'flaeche_ha'],
            0.005,
            1,
            0.01,
            2,
            0.1,
            5,
            1,
            10,
            2,
            20,
            3,
            30,
          ],
        ],
      },
      layout: {
        visibility: 'none',
      },
    },
    {
      id: 'hemp',
      type: 'circle',
      source: 'hemp',
      'source-layer': 'Hanf_2025',
      paint: {
        'circle-color': 'rgb(30, 255, 0)',
        'circle-opacity': 0.5,
        'circle-radius': [
          'interpolate',
          ['linear'],
          ['zoom'],
          10,
          5,
          16,
          [
            'interpolate',
            ['linear'],
            ['get', 'flaeche_ha'],
            0.005,
            1,
            0.01,
            2,
            0.1,
            5,
            1,
            10,
            2,
            20,
            3,
            30,
          ],
        ],
        'circle-stroke-color': 'rgb(25, 204, 2)',
        'circle-stroke-width': 0.2,
      },
      layout: {
        visibility: 'none',
      },
    },
    {
      id: 'hemp-eu',
      type: 'circle',
      source: 'hemp_eu',
      'source-layer': 'listHemp_EU_4326_2026',
      paint: {
        'circle-color': 'rgb(30, 255, 0)',
        'circle-opacity': 0.5,
        'circle-radius': [
          'interpolate',
          ['linear'],
          ['zoom'],
          10,
          5,
          16,
          [
            'interpolate',
            ['linear'],
            ['get', 'flaeche_ha'],
            0.005,
            1,
            0.01,
            2,
            0.1,
            5,
            1,
            10,
            2,
            20,
            3,
            30,
          ],
        ],
        'circle-stroke-color': 'rgb(25, 204, 2)',
        'circle-stroke-width': 0.2,
      },
      layout: {
        visibility: 'none',
      },
    },
    {
      id: 'flax',
      type: 'circle',
      source: 'flax',
      'source-layer': 'Flax_2025',
      paint: {
        'circle-color': 'rgb(121, 134, 203)',
        'circle-opacity': 0.5,
        'circle-radius': [
          'interpolate',
          ['linear'],
          ['zoom'],
          10,
          2,
          16,
          [
            'interpolate',
            ['linear'],
            ['coalesce', ['get', 'flaeche_ha'], ['get', 'sf_adm_de'], 0],
            0.005,
            1,
            0.01,
            2,
            0.1,
            5,
            1,
            10,
            2,
            20,
            3,
            30,
          ],
        ],
        'circle-stroke-color': 'rgb(48, 63, 159)',
        'circle-stroke-width': 0.2,
      },
      layout: {
        visibility: 'none',
      },
    },
    {
      id: 'flax-eu',
      type: 'circle',
      source: 'flax_eu',
      'source-layer': 'listFlax_EU_4326_2026',
      paint: {
        'circle-color': 'rgb(121, 134, 203)',
        'circle-opacity': 0.5,
        'circle-radius': [
          'interpolate',
          ['linear'],
          ['zoom'],
          10,
          2,
          16,
          [
            'interpolate',
            ['linear'],
            ['coalesce', ['get', 'flaeche_ha'], ['get', 'sf_adm_de'], 0],
            0.005,
            1,
            0.01,
            2,
            0.1,
            5,
            1,
            10,
            2,
            20,
            3,
            30,
          ],
        ],
        'circle-stroke-color': 'rgb(48, 63, 159)',
        'circle-stroke-width': 0.2,
      },
      layout: {
        visibility: 'none',
      },
    },
    {
      id: 'sheep',
      type: 'circle',
      source: 'sheep',
      'source-layer': 'Schafe_4326_20260413',
      paint: {
        'circle-color': '#08519c',
        'circle-opacity': 0.5,
        'circle-radius': [
          'interpolate',
          ['linear'],
          ['zoom'],
          8,
          2,
          10,
          ['interpolate', ['linear'], ['get', 'count'], 1, 5, 500, 20],
        ],
        'circle-stroke-color': 'rgb(37, 14, 240)',
        'circle-stroke-width': 0.2,
      },
      layout: {
        visibility: 'none',
      },
    },
    {
      id: 'reynoutria_japonica',
      type: 'circle',
      source: 'reynoutria_japonica',
      'source-layer': 'Reynoutria_Japonica_2026_2025',
      paint: {
        'circle-color': 'rgb(255, 0, 234)',
        'circle-opacity': 0.5,
        'circle-radius': ['interpolate', ['linear'], ['zoom'], 1, 5, 10, 5, 16, 10],
        'circle-stroke-color': 'rgb(214, 2, 197)',
        'circle-stroke-width': 0.2,
      },
      layout: {
        visibility: 'none',
      },
    },
    {
      id: 'demolition',
      type: 'circle',
      source: 'demolition',
      'source-layer': 'Abriss_4326_2025',
      paint: {
        'circle-color': '#08519c',
        'circle-opacity': 0.5,
        'circle-radius': [
          'interpolate',
          ['linear'],
          ['zoom'],
          1,
          5,
          5,
          5,
          16,
          ['max', 5, ['/', ['to-number', ['get', 'surface area']], 100]],
        ],
        'circle-stroke-color': 'rgb(37, 14, 240)',
        'circle-stroke-width': 0.2,
      },
      layout: {
        visibility: 'none',
      },
    },
    {
      id: 'woods',
      type: 'raster',
      source: 'woods',
      paint: {
        'raster-opacity': 0.5,
      },
      layout: {
        visibility: 'none',
      },
    },
    {
      id: 'woods-fr',
      type: 'raster',
      source: 'woods_fr',
      paint: {
        'raster-opacity': 0.5,
      },
      layout: {
        visibility: 'none',
      },
    },
    // {
    //   id: 'ramming_earth',
    //   type: 'raster',
    //   source: 'ramming_earth',
    //   paint: {
    //     'raster-opacity': 0.5,
    //   },
    //   layout: {
    //     visibility: 'none',
    //   },
    // },
    // {
    //   id: 'adobe_earth',
    //   type: 'raster',
    //   source: 'adobe_earth',
    //   paint: {
    //     'raster-opacity': 0.5,
    //   },
    //   layout: {
    //     visibility: 'none',
    //   },
    // },
    ...Object.keys(soilRasters).map((id) => ({
      id,
      type: 'raster' as const,
      source: id,
      paint: {
        'raster-opacity': 0.4,
      },
      layout: {
        visibility: 'none' as const,
      },
    })),
    {
      id: 'soil_intersect',
      type: 'raster',
      source: 'soil_intersect',
      paint: { 'raster-opacity': 0.6 },
      layout: { visibility: 'none' },
    },
  ],
};
