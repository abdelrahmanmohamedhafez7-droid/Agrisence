/**
 * The miniature farm: one original, fully procedural WebGL scene.
 *
 * Every mesh here is built from numbers in this file. No model, texture, font or image is
 * downloaded, and nothing in the scene is a data source: it draws what it is told.
 *
 * What each part is allowed to mean is decided by the caller, not here:
 *  - `moisture` colours the soil bed and sets its water band. It is a *preview of an input*.
 *  - `vents.a` / `vents.b` hinge independently, and only a confirmed position opens or closes them.
 *    A position that is not known is drawn as neither: the window gives way to a pale panel with a
 *    question mark, which cannot be mistaken for a closed one.
 *  - `water` runs drops along the lines of the place on show, and only a cycle recorded as running
 *    should set it.
 *  - `selected` outlines the soil bed when its editor has focus.
 *
 * This module is imported lazily, after the page's HTML is usable, so Three.js never delays a
 * form or a reading.
 */
import {
  ACESFilmicToneMapping, BoxGeometry, BufferGeometry, CapsuleGeometry, CatmullRomCurve3, Color,
  ConeGeometry, CylinderGeometry, DirectionalLight, DoubleSide, ExtrudeGeometry, Float32BufferAttribute,
  Group, HemisphereLight, IcosahedronGeometry, InstancedMesh, LineBasicMaterial, LineSegments, Matrix4,
  CanvasTexture, EdgesGeometry, FrontSide, MathUtils, Mesh, MeshBasicMaterial, MeshStandardMaterial, Object3D, PCFShadowMap,
  PerspectiveCamera, PlaneGeometry, PointLight, Raycaster, Scene, Shape, SphereGeometry,
  SRGBColorSpace, TubeGeometry, Vector2, Vector3, WebGLRenderer
} from "three";
import type { Material } from "three";
import { SceneCamera } from "./SceneCamera";
import type { Rect, SceneHome, Zoom } from "./SceneCamera";

export type SceneView = "hero" | "house" | "field" | "bench";

export type SceneWindow = "open" | "closed" | "unknown";

export type SceneState = {
  view: SceneView;
  dusk: boolean;
  /** Soil moisture to preview on the bed, 0–100, or null for "no value given". */
  moisture: number | null;
  vents: { a: SceneWindow; b: SceneWindow };
  water: boolean;
  selected: boolean;
};

export type SceneStats = { frames: number; averageMs: number; worstMs: number; pixelRatio: number };

/**
 * From which side each view shows the farm, and what its buttons zoom to first. The distance is not
 * written here: `SceneCamera` works it out, so that all of the farm is seen in every box.
 */
const HOME: Record<SceneView, SceneHome> = {
  hero: { azimuth: 0.5, polar: 1.06, focus: [0.2, 0.75, 0] },
  /** A greenhouse plot: the glass house and its two roof windows. */
  house: { azimuth: 0.36, polar: 1.04, focus: [-3.1, 1.35, 0] },
  /** An open-field plot: the crop rows, seen from their own side. */
  field: { azimuth: 0.98, polar: 1.0, focus: [3.9, 0.45, 0.2] },
  bench: { azimuth: 0.34, polar: 1.13, focus: [-2.9, 1.05, 0.6] }
};

const DAY = {
  sky: "#dff0ea", ground: "#a98a5f", sun: "#fff1d0", sunPower: 3.0, hemi: 1.35,
  grass: "#7fa25a", grassEdge: "#5f8445", soil: "#7a5232", soilDeep: "#5b3b25", stone: "#cbbb99",
  frame: "#f6f3e8", glass: "#cfe9e4", glassOpacity: 0.2, lamp: 0
};
const DUSK = {
  sky: "#8ea6d8", ground: "#3a2f3a", sun: "#ff9d64", sunPower: 2.1, hemi: 1.9,
  grass: "#5b8a68", grassEdge: "#2f5041", soil: "#6d4b3c", soilDeep: "#523a35", stone: "#a59a8b",
  frame: "#d9d6cf", glass: "#ffd9a0", glassOpacity: 0.22, lamp: 9
};

const DRY = new Color("#c39a68");
const MOIST = new Color("#3f2818");

function roundedRect(width: number, depth: number, radius: number): Shape {
  const x = -width / 2;
  const y = -depth / 2;
  const shape = new Shape();
  shape.moveTo(x + radius, y);
  shape.lineTo(x + width - radius, y);
  shape.quadraticCurveTo(x + width, y, x + width, y + radius);
  shape.lineTo(x + width, y + depth - radius);
  shape.quadraticCurveTo(x + width, y + depth, x + width - radius, y + depth);
  shape.lineTo(x + radius, y + depth);
  shape.quadraticCurveTo(x, y + depth, x, y + depth - radius);
  shape.lineTo(x, y + radius);
  shape.quadraticCurveTo(x, y, x + radius, y);
  return shape;
}

/** The panel of a window whose position is not known: pale stripes and a question mark. */
function unknownPanel(): CanvasTexture {
  const board = document.createElement("canvas");
  board.width = 256;
  board.height = 160;
  const paint = board.getContext("2d");
  if (paint) {
    paint.fillStyle = "#e9e4d6";
    paint.fillRect(0, 0, 256, 160);
    paint.strokeStyle = "#c9c0aa";
    paint.lineWidth = 12;
    for (let x = -160; x < 256; x += 40) {
      paint.beginPath(); paint.moveTo(x, 160); paint.lineTo(x + 160, 0); paint.stroke();
    }
    paint.fillStyle = "#4a4436";
    paint.font = "700 120px sans-serif";
    paint.textAlign = "center";
    paint.textBaseline = "middle";
    paint.fillText("?", 128, 86);
  }
  const texture = new CanvasTexture(board);
  texture.colorSpace = SRGBColorSpace;
  return texture;
}

/** A small deterministic generator: the same farm is drawn every time. */
function seeded(seed: number): () => number {
  let value = seed;
  return () => {
    value = (value * 16807) % 2147483647;
    return value / 2147483647;
  };
}

/** One leaf blade: a folded diamond, so flat shading catches light on both halves. */
function leafGeometry(length: number, width: number, droop: number): BufferGeometry {
  const w = width / 2;
  const vertices = new Float32Array([
    0, 0, 0,   -w, length * 0.42, 0.1 * length,   0, length * 0.5, 0,
    0, 0, 0,   0, length * 0.5, 0,   w, length * 0.42, 0.1 * length,
    -w, length * 0.42, 0.1 * length,   0, length, -droop,   0, length * 0.5, 0,
    0, length * 0.5, 0,   0, length, -droop,   w, length * 0.42, 0.1 * length
  ]);
  const geometry = new BufferGeometry();
  geometry.setAttribute("position", new Float32BufferAttribute(vertices, 3));
  geometry.computeVertexNormals();
  return geometry;
}

export class FarmScene {
  private readonly renderer: WebGLRenderer;
  private readonly scene = new Scene();
  private readonly camera = new PerspectiveCamera(30, 1);
  private readonly hemi = new HemisphereLight();
  private readonly sun = new DirectionalLight();
  private readonly lamps: PointLight[] = [];
  private readonly time = { value: 0 };
  private readonly raycaster = new Raycaster();
  private readonly pointer = new Vector2();

  private readonly materials: Record<string, MeshStandardMaterial> = {};
  private readonly ventA = new Group();
  private readonly ventB = new Group();
  private bedSoil!: Mesh;
  private bedWater!: Mesh;
  private bedOutline!: LineSegments;
  private unknown: MeshBasicMaterial | null = null;
  private drops!: InstancedMesh;
  private readonly dropSeeds: { x: number; y: number; z: number; offset: number; field: boolean }[] = [];

  private state: SceneState;
  private readonly eased = { moisture: 45, ventA: 0, ventB: 0, water: 0, dusk: 0 };
  private readonly view: SceneCamera;
  private raf = 0;
  /** The model moves by itself. */
  private running = false;
  /** At rest, but something the reader asked for is still on its way. */
  private waking = false;
  /** Less motion was asked for: at rest, everything arrives at once. */
  calm = false;
  private last = 0;
  private frames = 0;
  private slow = 0;
  /** The reader asked for motion on a slow device: it is not taken away again. */
  insisted = false;
  private quality = 0;
  private readonly samples: number[] = [];
  private disposed = false;
  /** Called once when even the lightest settings cannot keep up; the page then rests the scene. */
  onSlow: (() => void) | null = null;

  constructor(private readonly canvas: HTMLCanvasElement, initial: SceneState) {
    this.state = initial;
    this.renderer = new WebGLRenderer({ canvas, antialias: true, alpha: true,
                                        powerPreference: "low-power" });
    this.renderer.outputColorSpace = SRGBColorSpace;
    this.renderer.toneMapping = ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.05;
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = PCFShadowMap;
    // Shadows are recomputed only when something that casts one has moved.
    this.renderer.shadowMap.autoUpdate = false;
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75));
    this.build();
    this.view = new SceneCamera(this.camera, HOME[initial.view]);
    this.view.measure((visit) => this.eachPoint(visit));
    this.settle();
  }

  /* ---------------------------------------------------------------- building */

  private material(name: string, color: string, options: Partial<{
    roughness: number; metalness: number; opacity: number; flat: boolean; sway: number;
    doubleSide: boolean; emissive: string;
  }> = {}): MeshStandardMaterial {
    const existing = this.materials[name];
    if (existing) return existing;
    const material = new MeshStandardMaterial({
      color, roughness: options.roughness ?? 0.85, metalness: options.metalness ?? 0,
      flatShading: options.flat ?? true,
      transparent: options.opacity !== undefined, opacity: options.opacity ?? 1,
      depthWrite: options.opacity === undefined,
      side: options.doubleSide ? DoubleSide : FrontSide
    });
    if (options.emissive) material.emissive = new Color(options.emissive);
    if (options.sway) {
      const amount = options.sway.toFixed(3);
      material.onBeforeCompile = (shader) => {
        shader.uniforms.uTime = this.time;
        shader.vertexShader = `uniform float uTime;\n${shader.vertexShader}`.replace(
          "#include <begin_vertex>",
          `#include <begin_vertex>
           #ifdef USE_INSTANCING
             vec3 root = (instanceMatrix * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
             float gust = sin(uTime * 1.1 + root.x * 0.55 + root.z * 0.35)
                        + 0.45 * sin(uTime * 2.3 + root.x * 1.7);
             transformed.x += gust * ${amount} * position.y;
             transformed.z += gust * ${amount} * 0.5 * position.y;
           #endif`);
      };
    }
    this.materials[name] = material;
    return material;
  }

  private add(geometry: BufferGeometry, material: Material, x = 0, y = 0, z = 0,
              parent: Object3D = this.scene, shadow = true): Mesh {
    const mesh = new Mesh(geometry, material);
    mesh.position.set(x, y, z);
    mesh.castShadow = shadow;
    mesh.receiveShadow = true;
    parent.add(mesh);
    return mesh;
  }

  private tube(points: [number, number, number][], radius: number, material: Material): Mesh {
    const curve = new CatmullRomCurve3(points.map(([x, y, z]) => new Vector3(x, y, z)), false,
                                       "catmullrom", 0.02);
    return this.add(new TubeGeometry(curve, Math.max(points.length * 6, 12), radius, 6), material);
  }

  private build(): void {
    this.scene.add(this.hemi, this.sun, this.sun.target);
    this.sun.position.set(9, 13, 8);
    this.sun.castShadow = true;
    this.sun.shadow.mapSize.set(1024, 1024);
    this.sun.shadow.camera.left = -10;
    this.sun.shadow.camera.right = 10;
    this.sun.shadow.camera.top = 9;
    this.sun.shadow.camera.bottom = -9;
    this.sun.shadow.camera.far = 40;
    this.sun.shadow.bias = -0.0012;
    this.sun.shadow.normalBias = 0.03;

    this.buildGround();
    this.buildGreenhouse();
    this.buildField();
    this.buildWater();
    this.buildTrees();
  }

  private buildGround(): void {
    const slab = (width: number, depth: number, radius: number, height: number, bevel: number) =>
      new ExtrudeGeometry(roundedRect(width, depth, radius), {
        depth: height, bevelEnabled: true, bevelSize: bevel, bevelThickness: bevel,
        bevelSegments: 3, curveSegments: 10
      }).rotateX(-Math.PI / 2);
    // Three strata, cut like a slice of land: the section is the point of a diorama.
    this.add(slab(15.2, 9.4, 1.4, 0.14, 0.08), this.material("grass", DAY.grass, { flat: false }), 0, -0.3, 0);
    this.add(slab(15.1, 9.3, 1.4, 0.4, 0.06), this.material("soil", DAY.soil), 0, -0.86, 0);
    this.add(slab(14.7, 8.9, 1.3, 0.34, 0.12), this.material("soilDeep", DAY.soilDeep), 0, -1.42, 0);

    const random = seeded(11);
    const pebble = this.material("stone", DAY.stone);
    // Pebbles in the cut face, and a stepping path from the front edge to the house door.
    for (let index = 0; index < 34; index += 1) {
      const front = index % 2 === 0;
      const size = 0.06 + random() * 0.1;
      const stone = this.add(new IcosahedronGeometry(size, 0), pebble,
        front ? -6.6 + random() * 13.2 : 7.55, -1.25 + random() * 0.6,
        front ? 4.68 : -3.6 + random() * 7.2, this.scene, false);
      stone.rotation.set(random() * 3, random() * 3, 0);
    }
    for (let index = 0; index < 5; index += 1) {
      const step = this.add(new CylinderGeometry(0.34, 0.38, 0.09, 7), pebble,
        0.2 + Math.sin(index) * 0.12, 0, 4.2 - index * 0.86);
      step.rotation.y = random() * 3;
    }
    const tuft = new InstancedMesh(new ConeGeometry(0.035, 0.24, 3),
      this.material("tuft", "#8fb465", { sway: 0.12 }), 150);
    const helper = new Object3D();
    for (let index = 0; index < tuft.count; index += 1) {
      const edge = random();
      const x = -7.1 + random() * 14.2;
      const z = edge < 0.5 ? 3.55 + random() * 0.9 : -4.45 + random() * 0.8;
      helper.position.set(x, 0.02, z);
      helper.rotation.y = random() * 3;
      helper.scale.setScalar(0.6 + random() * 0.8);
      helper.updateMatrix();
      tuft.setMatrixAt(index, helper.matrix);
    }
    this.scene.add(tuft);
  }

  private buildGreenhouse(): void {
    const house = new Group();
    house.position.set(-3.5, 0, 0);
    this.scene.add(house);
    const frame = this.material("frame", DAY.frame, { roughness: 0.5 });
    const glass = this.material("glass", DAY.glass, { opacity: DAY.glassOpacity, roughness: 0.15,
      metalness: 0.1, doubleSide: true });
    const L = 6.2;
    const W = 5.2;
    const H = 1.75;
    const R = 3.35;
    const slope = Math.hypot(W / 2, R - H);
    const tilt = Math.atan2(R - H, W / 2);

    this.add(new BoxGeometry(L + 0.35, 0.1, W + 0.35), this.material("floor", "#d9ceb4"), 0, 0.03, 0, house);
    // Knee wall: full at the back and the ends, cut away along the front so the beds show.
    const wall = this.material("wall", "#e7dcc3");
    this.add(new BoxGeometry(L + 0.12, 0.42, 0.12), wall, 0, 0.25, -W / 2, house);
    this.add(new BoxGeometry(0.12, 0.42, W), wall, -L / 2, 0.25, 0, house);
    this.add(new BoxGeometry(0.12, 0.42, W * 0.32), wall, L / 2, 0.25, -W * 0.34, house);

    const bar = (from: Vector3, to: Vector3, thickness = 0.075) => {
      const length = from.distanceTo(to);
      const mesh = this.add(new BoxGeometry(thickness, thickness, length), frame, 0, 0, 0, house);
      mesh.position.copy(from).lerp(to, 0.5);
      mesh.lookAt(house.localToWorld(to.clone()));
      return mesh;
    };
    house.updateMatrixWorld();
    const bays = 5;
    for (let index = 0; index <= bays; index += 1) {
      const x = -L / 2 + (L / bays) * index;
      const back = new Vector3(x, 0.45, -W / 2);
      const backTop = new Vector3(x, H, -W / 2);
      const ridge = new Vector3(x, R, 0);
      const frontTop = new Vector3(x, H, W / 2);
      bar(back, backTop);
      bar(backTop, ridge);
      bar(ridge, frontTop);
      if (index === 0 || index === bays) bar(frontTop, new Vector3(x, 0.05, W / 2), 0.09);
    }
    bar(new Vector3(-L / 2, R, 0), new Vector3(L / 2, R, 0), 0.11);
    bar(new Vector3(-L / 2, H, -W / 2), new Vector3(L / 2, H, -W / 2));
    bar(new Vector3(-L / 2, H, W / 2), new Vector3(L / 2, H, W / 2), 0.1);

    // Glass: back wall, end walls, both roof slopes with an opening left for each vent.
    this.add(new PlaneGeometry(L, H - 0.45), glass, 0, (H + 0.45) / 2, -W / 2, house, false);
    const gable = new Shape();
    gable.moveTo(-W / 2, 0.45);
    gable.lineTo(-W / 2, H);
    gable.lineTo(0, R);
    gable.lineTo(W / 2, H);
    gable.lineTo(W / 2, 0.45);
    const end = new ExtrudeGeometry(gable, { depth: 0.02, bevelEnabled: false }).rotateY(Math.PI / 2);
    this.add(end, glass, -L / 2, 0, 0, house, false);

    const pane = (x: number, width: number, from: number, to: number, side: 1 | -1) => {
      const mesh = this.add(new PlaneGeometry(width, to - from), glass, 0, 0, 0, house, false);
      const middle = (from + to) / 2;
      mesh.position.set(x, R - Math.sin(tilt) * middle, side * Math.cos(tilt) * middle);
      mesh.rotation.x = side * (-Math.PI / 2 + tilt);
      return mesh;
    };
    const bay = L / bays;
    const ventLength = slope * 0.46;
    for (const side of [1, -1] as const) {
      // The front slope loses its last bay: that is the cutaway you look in through.
      const ventBay = side === 1 ? 1 : 3;
      for (let index = 0; index < bays; index += 1) {
        const x = -L / 2 + bay * (index + 0.5);
        if (side === 1 && index >= 3) continue;
        if (index === ventBay || index === ventBay + 1) {
          pane(x, bay - 0.08, ventLength, slope, side);
          continue;
        }
        pane(x, bay - 0.08, 0.04, slope, side);
      }
      const vent = side === 1 ? this.ventA : this.ventB;
      vent.position.set(-L / 2 + bay * (ventBay + 1), R + 0.05, side * 0.03);
      vent.rotation.order = "YXZ";
      vent.rotation.y = side === 1 ? 0 : Math.PI;
      const leaf = new Group();
      leaf.name = "leaf";
      vent.add(leaf);
      const width = bay * 2 - 0.1;
      const ventGlass = this.material("ventGlass", "#a9dcd2", { opacity: 0.5, roughness: 0.2,
        doubleSide: true });
      this.add(new BoxGeometry(width, 0.03, ventLength), ventGlass, 0, 0, ventLength / 2, leaf);
      const rim = this.material("ventFrame", "#2f6b4d", { roughness: 0.5 });
      this.add(new BoxGeometry(width + 0.06, 0.08, 0.08), rim, 0, 0, ventLength, leaf);
      this.add(new BoxGeometry(width + 0.06, 0.08, 0.08), rim, 0, 0, 0, leaf);
      this.add(new BoxGeometry(0.08, 0.08, ventLength), rim, -width / 2, 0, ventLength / 2, leaf);
      this.add(new BoxGeometry(0.08, 0.08, ventLength), rim, width / 2, 0, ventLength / 2, leaf);
      this.unknown ??= new MeshBasicMaterial({ map: unknownPanel(), side: DoubleSide });
      const panel = this.add(new PlaneGeometry(width, ventLength), this.unknown, 0, 0, 0, vent, false);
      panel.name = "unknown";
      panel.receiveShadow = false;
      // In the slope of the roof, a little above it, and upright for whoever faces that slope.
      panel.rotation.x = -Math.PI / 2 + tilt;
      panel.position.set(0, 0.06 - Math.sin(tilt) * (ventLength / 2), Math.cos(tilt) * (ventLength / 2));
      panel.visible = false;
      vent.userData.tilt = tilt;
      house.add(vent);
    }

    // Two raised beds. The front one is the selectable soil bed with a glass-fronted section.
    const timber = this.material("timber", "#a06f43");
    const buildBed = (z: number, front: boolean) => {
      const bedL = 5.4;
      const bedW = 1.25;
      this.add(new BoxGeometry(bedL + 0.16, 0.52, 0.09), timber, 0, 0.32, z - bedW / 2, house);
      this.add(new BoxGeometry(0.09, 0.52, bedW), timber, -bedL / 2 - 0.04, 0.32, z, house);
      this.add(new BoxGeometry(0.09, 0.52, bedW), timber, bedL / 2 + 0.04, 0.32, z, house);
      const soil = this.add(new BoxGeometry(bedL, 0.5, bedW),
        front ? this.material("bed", "#6d482b", { flat: false }) : this.material("bedBack", "#5d3e27"),
        0, 0.33, z, house);
      if (front) {
        this.bedSoil = soil;
        soil.name = "bed";
        this.add(new BoxGeometry(bedL + 0.16, 0.06, 0.07), timber, 0, 0.09, z + bedW / 2 + 0.03, house);
        this.bedWater = this.add(new BoxGeometry(bedL - 0.04, 0.46, 0.03),
          this.material("bedWater", "#3f93b8", { opacity: 0.42, roughness: 0.2 }),
          0, 0.1, z + bedW / 2 + 0.03, house, false);
        this.bedOutline = new LineSegments(
          new EdgesGeometry(new BoxGeometry(bedL + 0.26, 0.64, bedW + 0.26)),
          new LineBasicMaterial({ color: "#f2b84b" }));
        this.bedOutline.position.set(0, 0.33, z);
        this.bedOutline.visible = false;
        house.add(this.bedOutline);
      } else {
        this.add(new BoxGeometry(bedL + 0.16, 0.52, 0.09), timber, 0, 0.32, z + bedW / 2, house);
      }
    };
    buildBed(-1.35, false);
    buildBed(1.1, true);
    this.buildTomatoes(house, [-1.35, 1.1]);

    const strip = this.material("lamp", "#fff3d1", { emissive: "#ffc873" });
    for (const x of [-1.6, 1.6]) {
      this.add(new BoxGeometry(1.7, 0.06, 0.16), strip, x, R - 0.55, -0.2, house, false);
      const lamp = new PointLight("#ffbf70", 0, 7, 1.6);
      lamp.position.set(x, R - 0.8, 0);
      house.add(lamp);
      this.lamps.push(lamp);
    }
  }

  private buildTomatoes(house: Group, rows: number[]): void {
    const perRow = 8;
    const leavesPerPlant = 15;
    const total = rows.length * perRow;
    const random = seeded(29);
    const helper = new Object3D();
    const stems = new InstancedMesh(new CylinderGeometry(0.022, 0.032, 1, 5).translate(0, 0.5, 0),
      this.material("stem", "#5e8a43", { sway: 0.012 }), total);
    const leaves = new InstancedMesh(leafGeometry(0.42, 0.26, 0.14),
      this.material("leafTomato", "#ffffff", { sway: 0.05, doubleSide: true }), total * leavesPerPlant);
    const fruit = new InstancedMesh(new SphereGeometry(0.075, 8, 6),
      this.material("fruit", "#ffffff", { roughness: 0.4, flat: false }), total * 4);
    const greens = ["#3f7d43", "#4f9150", "#63a556", "#357046"].map((entry) => new Color(entry));
    const ripe = ["#c9402f", "#d9572f", "#e8953d", "#9fb244"].map((entry) => new Color(entry));
    let leafIndex = 0;
    let fruitIndex = 0;
    rows.forEach((z, rowIndex) => {
      for (let plant = 0; plant < perRow; plant += 1) {
        const x = -2.4 + (4.8 / (perRow - 1)) * plant;
        const height = 0.95 + random() * 0.35;
        helper.position.set(x, 0.56, z + (random() - 0.5) * 0.12);
        helper.rotation.set(0, 0, 0);
        helper.scale.set(1, height, 1);
        helper.updateMatrix();
        stems.setMatrixAt(rowIndex * perRow + plant, helper.matrix);
        const base = helper.position.clone();
        for (let leaf = 0; leaf < leavesPerPlant; leaf += 1) {
          const level = leaf / leavesPerPlant;
          const angle = leaf * 2.4 + random() * 0.5;
          helper.position.set(base.x, base.y + 0.12 + level * height * 0.92, base.z);
          helper.rotation.set(0, 0, 0);
          helper.rotateY(angle);
          helper.rotateX(0.75 + (1 - level) * 0.75);
          helper.scale.setScalar(0.72 + Math.sin(level * Math.PI) * 0.55);
          helper.updateMatrix();
          leaves.setMatrixAt(leafIndex, helper.matrix);
          leaves.setColorAt(leafIndex, greens[Math.floor(random() * greens.length)]!);
          leafIndex += 1;
        }
        for (let berry = 0; berry < 4; berry += 1) {
          const angle = random() * Math.PI * 2;
          helper.position.set(base.x + Math.cos(angle) * 0.17,
            base.y + 0.22 + berry * 0.2, base.z + Math.sin(angle) * 0.17);
          helper.rotation.set(0, 0, 0);
          helper.scale.setScalar(0.8 + random() * 0.5);
          helper.updateMatrix();
          fruit.setMatrixAt(fruitIndex, helper.matrix);
          fruit.setColorAt(fruitIndex, ripe[Math.floor(random() * ripe.length)]!);
          fruitIndex += 1;
        }
      }
    });
    for (const mesh of [stems, leaves, fruit]) {
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      house.add(mesh);
    }
  }

  private buildField(): void {
    const random = seeded(71);
    const helper = new Object3D();
    const ridge = this.material("furrow", "#80552f");
    const rows = [-3.0, -2.0, -1.0, 0.0, 1.0, 2.0, 3.0];
    for (const z of rows) {
      const mound = this.add(new CapsuleGeometry(0.33, 5.4, 3, 8), ridge, 4.15, -0.06, z);
      mound.rotation.z = Math.PI / 2;
      mound.scale.set(0.78, 1, 1);
    }
    // Front rows: broad heads of leaves. Back rows: tall grain, so the field has a skyline.
    const heads = rows.filter((z) => z >= 0);
    const headCount = heads.length * 10;
    const blades = 9;
    const lettuce = new InstancedMesh(leafGeometry(0.34, 0.3, 0.05),
      this.material("leafHead", "#ffffff", { sway: 0.03, doubleSide: true }), headCount * blades);
    const tints = ["#8dbb5a", "#a3cb68", "#76a951", "#b9d982"].map((entry) => new Color(entry));
    let index = 0;
    for (const z of heads) {
      for (let plant = 0; plant < 10; plant += 1) {
        const x = 1.6 + plant * 0.56;
        const size = 0.85 + random() * 0.35;
        for (let blade = 0; blade < blades; blade += 1) {
          const inner = blade < 4;
          helper.position.set(x, 0.17, z);
          helper.rotation.set(0, 0, 0);
          helper.rotateY((blade / (inner ? 4 : 5)) * Math.PI * 2 + (inner ? 0.4 : 0) + random() * 0.3);
          helper.rotateX(inner ? 0.42 : 1.0);
          helper.scale.setScalar(size * (inner ? 0.85 : 1.05));
          helper.updateMatrix();
          lettuce.setMatrixAt(index, helper.matrix);
          lettuce.setColorAt(index, tints[inner ? 3 - Math.floor(random() * 2) * 2 : Math.floor(random() * 3)]!);
          index += 1;
        }
      }
    }
    const grainRows = rows.filter((z) => z < 0);
    const perRow = 62;
    const stalks = new InstancedMesh(new ConeGeometry(0.03, 1, 4).translate(0, 0.5, 0),
      this.material("stalk", "#ffffff", { sway: 0.055 }), grainRows.length * perRow);
    const ears = new InstancedMesh(new CapsuleGeometry(0.045, 0.16, 2, 5).translate(0, 1.02, 0),
      this.material("ear", "#ffffff", { sway: 0.055 }), grainRows.length * perRow);
    const straw = ["#b9a64f", "#c9b45c", "#9fa04a"].map((entry) => new Color(entry));
    const gold = ["#dfb650", "#e8c468", "#d3a23f"].map((entry) => new Color(entry));
    index = 0;
    for (const z of grainRows) {
      for (let stalk = 0; stalk < perRow; stalk += 1) {
        helper.position.set(1.5 + (stalk / perRow) * 5.3, 0.1, z + (random() - 0.5) * 0.42);
        helper.rotation.set((random() - 0.5) * 0.14, random() * 3, (random() - 0.5) * 0.14);
        const height = 0.82 + random() * 0.32;
        helper.scale.set(1, height, 1);
        helper.updateMatrix();
        stalks.setMatrixAt(index, helper.matrix);
        ears.setMatrixAt(index, helper.matrix);
        stalks.setColorAt(index, straw[index % 3]!);
        ears.setColorAt(index, gold[Math.floor(random() * 3)]!);
        index += 1;
      }
    }
    for (const mesh of [lettuce, stalks, ears]) {
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      this.scene.add(mesh);
    }
  }

  private buildWater(): void {
    const pipe = this.material("pipe", "#33484a", { roughness: 0.6 });
    const tank = this.material("tank", "#4f8ea6", { roughness: 0.4, flat: false });
    const steel = this.material("steel", "#8d8f86", { roughness: 0.5, metalness: 0.3 });
    // The tank stands behind the path, between the house and the field.
    this.add(new CylinderGeometry(0.62, 0.62, 1.25, 20), tank, 0.5, 1.5, -3.55);
    this.add(new ConeGeometry(0.68, 0.32, 20), steel, 0.5, 2.28, -3.55);
    for (const [x, z] of [[0.1, -3.15], [0.9, -3.15], [0.1, -3.95], [0.9, -3.95]] as const) {
      this.add(new CylinderGeometry(0.045, 0.045, 0.9, 5), steel, x, 0.45, z);
    }
    this.tube([[0.5, 0.95, -3.0], [0.8, 0.5, -2.95], [0.95, 0.24, -2.6], [0.95, 0.22, 3.1]], 0.055, pipe);
    for (const z of [-3.0, -2.0, -1.0, 0.0, 1.0, 2.0, 3.0]) {
      this.tube([[0.95, 0.22, z], [1.4, 0.27, z + 0.18], [6.8, 0.27, z + 0.18]], 0.028, pipe);
    }
    this.tube([[0.95, 0.24, 1.35], [0.0, 0.66, 1.35], [-0.9, 0.66, 1.35], [-6.1, 0.66, 1.35]], 0.032, pipe);
    this.tube([[0.95, 0.24, -1.1], [0.0, 0.66, -1.1], [-0.9, 0.66, -1.1], [-6.1, 0.66, -1.1]], 0.032, pipe);

    for (const z of [1.42, -1.03]) {
      for (let index = 0; index < 11; index += 1) {
        this.dropSeeds.push({ x: -5.9 + index * 0.48, y: 0.62, z, offset: index * 0.37, field: false });
      }
    }
    // The open field has its own lines; a watering there is drawn there.
    for (const z of [-3.0, -2.0, -1.0, 0.0, 1.0, 2.0, 3.0]) {
      for (let index = 0; index < 8; index += 1) {
        this.dropSeeds.push({ x: 1.75 + index * 0.66, y: 0.26, z: z + 0.2, offset: index * 0.37 + z * 0.21, field: true });
      }
    }
    this.drops = new InstancedMesh(new SphereGeometry(0.05, 7, 6),
      this.material("drop", "#4aa9d6", { roughness: 0.15, flat: false, emissive: "#1b5f82" }),
      this.dropSeeds.length * 3);
    this.drops.visible = false;
    this.drops.frustumCulled = false;
    this.scene.add(this.drops);
  }

  private buildTrees(): void {
    const trunk = this.material("trunk", "#8a6240");
    const frond = this.material("frond", "#4b8650", { doubleSide: true, sway: 0.05 });
    const random = seeded(5);
    const helper = new Object3D();
    const palms: [number, number, number][] = [[-6.95, -3.7, 3.4], [6.7, -4.05, 2.7], [-6.2, -4.25, 2.3]];
    const fronds = new InstancedMesh(leafGeometry(1.5, 0.42, 0.75), frond, palms.length * 11);
    let index = 0;
    for (const [x, z, height] of palms) {
      const lean = 0.25;
      this.tube([[x, -0.1, z], [x + lean * 0.4, height * 0.5, z], [x + lean, height, z]], 0.12, trunk);
      const crown = this.add(new IcosahedronGeometry(0.2, 0), trunk, x + lean, height, z);
      crown.scale.y = 1.2;
      for (let leaf = 0; leaf < 11; leaf += 1) {
        helper.position.set(x + lean, height + 0.05, z);
        helper.rotation.set(0, 0, 0);
        helper.rotateY((leaf / 11) * Math.PI * 2 + random() * 0.3);
        helper.rotateX(1.02 + (leaf % 2) * 0.38);
        helper.scale.setScalar(height * 0.32);
        helper.updateMatrix();
        fronds.setMatrixAt(index, helper.matrix);
        index += 1;
      }
    }
    fronds.castShadow = true;
    this.scene.add(fronds);
    const shrub = this.material("shrub", "#5d8f4c");
    for (const [x, z, size] of [[7.0, 3.6, 0.42], [6.45, 3.95, 0.3], [-7.0, 3.85, 0.36]] as const) {
      this.add(new IcosahedronGeometry(size, 1), shrub, x, size * 0.6, z);
    }
  }

  /* ---------------------------------------------------------------- behaviour */

  /** Put every eased value at its target, with no animation: the first frame is a true one. */
  private settle(): void {
    this.view.look(HOME[this.state.view]);
    this.view.step(0, false);
    this.eased.moisture = this.state.moisture ?? 45;
    this.eased.ventA = this.state.vents.a === "open" ? 1 : 0;
    this.eased.ventB = this.state.vents.b === "open" ? 1 : 0;
    this.eased.water = this.state.water ? 1 : 0;
    this.eased.dusk = this.state.dusk ? 1 : 0;
    this.apply(0);
    this.renderer.shadowMap.needsUpdate = true;
  }

  update(next: Partial<SceneState>): void {
    this.state = { ...this.state, ...next };
    this.view.look(HOME[this.state.view]);
    if (!this.running) { this.settle(); this.render(); }
  }

  /** Every point of the model, with the roof windows at both ends of their way. */
  private eachPoint(visit: (x: number, y: number, z: number) => void): void {
    const point = new Vector3();
    const place = new Matrix4();
    const leaves = [this.ventA, this.ventB].map((vent) => [vent.children[0]!, vent.userData.tilt as number] as const);
    for (const open of [0, 1]) {
      for (const [leaf, tilt] of leaves) leaf.rotation.x = tilt - open * 0.62;
      this.scene.updateMatrixWorld(true);
      this.scene.traverse((object) => {
        // Water is only ever drawn along lines that lie well inside the model.
        if (!(object instanceof Mesh) || object === this.drops) return;
        const points = (object.geometry as BufferGeometry).getAttribute("position");
        const copies = object instanceof InstancedMesh ? object.count : 1;
        for (let copy = 0; copy < copies; copy += 1) {
          place.copy(object.matrixWorld);
          if (object instanceof InstancedMesh) { object.getMatrixAt(copy, place); place.premultiply(object.matrixWorld); }
          for (let index = 0; index < points.count; index += 1) {
            point.fromBufferAttribute(points, index).applyMatrix4(place);
            visit(point.x, point.y, point.z);
          }
        }
      });
    }
  }

  /* -------------------------------------------------------- the reader's hand */

  set onZoom(listen: ((zoom: Zoom) => void) | null) { this.view.onZoom = listen; }

  /** Turn the model by a step. Used by drag, and by the labelled buttons beside the picture. */
  turn(azimuth: number, polar = 0): void { this.view.turn(azimuth, polar); this.wake(); }

  /** Choose what later zooming goes to. False where there is no farm under the point. */
  aim(clientX: number, clientY: number): boolean {
    const point = this.under(clientX, clientY);
    if (!point) return false;
    this.view.aim(point);
    this.wake();
    return true;
  }

  /** Above 1 comes nearer. `towards` keeps a point of the model where it is in the picture. */
  zoom(factor: number, towards: Vector3 | null = null): void { this.view.zoom(factor, towards); this.wake(); }

  /** Both in pixels of the picture. */
  carry(x: number, y: number): void {
    const box = this.canvas.getBoundingClientRect();
    this.view.carry((2 * x) / box.width, (-2 * y) / box.height);
    this.wake();
  }

  pan(x: number, y: number): void {
    const box = this.canvas.getBoundingClientRect();
    this.view.pan((2 * x) / box.width, (-2 * y) / box.height);
    this.wake();
  }

  reset(): void { this.view.reset(); this.wake(); }

  grip(on: boolean): void { this.view.grip(on); }

  /** The point of the model under a point of the screen. Glass is looked through, as an eye does. */
  under(clientX: number, clientY: number): Vector3 | null {
    this.point(clientX, clientY);
    let glass: Vector3 | null = null;
    for (const hit of this.raycaster.intersectObjects(this.scene.children, true)) {
      if (!(hit.object instanceof Mesh) || hit.object === this.drops) continue;
      let seen = true;
      for (let object: Object3D | null = hit.object; object; object = object.parent) seen &&= object.visible;
      if (!seen) continue;
      if (!(hit.object.material as Material).transparent) return hit.point;
      glass ??= hit.point;
    }
    return glass;
  }

  /** What sits under a point of the canvas: the soil bed, or nothing this scene names. */
  pick(clientX: number, clientY: number): "bed" | null {
    this.point(clientX, clientY);
    return this.raycaster.intersectObject(this.bedSoil, false).length ? "bed" : null;
  }

  private point(clientX: number, clientY: number): void {
    const box = this.canvas.getBoundingClientRect();
    this.pointer.set(((clientX - box.left) / box.width) * 2 - 1,
                     -((clientY - box.top) / box.height) * 2 + 1);
    this.raycaster.setFromCamera(this.pointer, this.camera);
  }

  /** How large the farm would be drawn in a box like this. */
  sizeIn(width: number, height: number, covers: Rect[]): number { return this.view.sizeIn(width, height, covers); }

  /** All of the farm is in view, and nothing was moved aside. */
  get whole(): boolean { return this.view.zoomed().atMin; }

  /** `covers`: what lies over the picture and must not hide any of the farm. */
  resize(width: number, height: number, covers?: Rect[]): void {
    if (width < 2 || height < 2) return;
    this.renderer.setSize(width, height, false);
    this.view.layout(width, height, covers);
    this.render();
  }

  start(): void {
    if (this.running || this.disposed) return;
    this.running = true;
    this.roll();
  }

  stop(): void {
    this.running = false;
    this.waking = false;
    cancelAnimationFrame(this.raf);
  }

  private roll(): void {
    cancelAnimationFrame(this.raf);
    this.last = performance.now();
    this.raf = requestAnimationFrame(this.frame);
  }

  /** At rest the reader's own turn or zoom is still drawn smoothly; then the drawing stops again. */
  private wake(): void {
    if (this.running || this.waking || this.disposed) return;
    if (this.calm) { this.apply(0); this.render(); return; }
    this.waking = true;
    this.roll();
  }

  private averageMs(): number {
    return this.samples.length
      ? this.samples.reduce((sum, value) => sum + value, 0) / this.samples.length : 0;
  }

  stats(): SceneStats {
    return { frames: this.frames, averageMs: this.averageMs(),
             worstMs: this.samples.length ? Math.max(...this.samples) : 0,
             pixelRatio: this.renderer.getPixelRatio() };
  }

  private readonly frame = (now: number): void => {
    if (!this.running && !this.waking) return;
    this.raf = requestAnimationFrame(this.frame);
    const elapsed = now - this.last;
    // A miniature does not need sixty frames; a slower machine gets a calmer rate, not a stall.
    // A hand on the model is followed at the screen's own rate.
    if (elapsed < (this.quality >= 2 ? 62 : this.view.handled ? 12 : 30)) return;
    this.last = now;
    const delta = Math.min(elapsed / 1000, 0.1);
    if (this.running) this.time.value += delta;
    const settled = this.apply(delta);
    this.render();
    this.frames += 1;
    if (!this.running) {
      if (settled) this.stop();
      return;
    }
    // The first frames also build the shaders, so they say nothing about the pace that follows.
    if (this.frames <= 2) return;
    if (this.samples.push(elapsed) > 120) this.samples.shift();
    this.adapt(elapsed);
  };

  /**
   * A slow device is found in its first seconds, not after ten. Quality falls first; when
   * the lightest drawing is still slow the page rests the model, and the reader can start it again.
   */
  private adapt(elapsed: number): void {
    this.slow = elapsed > (this.quality >= 2 ? 90 : 48) ? this.slow + 1 : Math.max(0, this.slow - 1);
    // A page that is still filling in is not a slow device, so stopping needs longer proof than drawing less.
    if (this.slow < (this.quality >= 2 ? 24 : 8)) return;
    this.slow = 0;
    if (this.quality >= 2) { if (!this.insisted) this.onSlow?.(); return; }
    this.lighten(elapsed > 90 ? 2 : this.quality + 1);
  }

  /** 1 draws at the screen's own size, 2 draws fewer pixels and fewer frames. */
  lighten(quality: number): void {
    this.quality = quality;
    this.renderer.setPixelRatio(quality >= 2 ? 0.8 : Math.min(this.renderer.getPixelRatio(), 1));
    const box = this.canvas.getBoundingClientRect();
    this.resize(box.width, box.height);
  }

  private apply(delta: number): boolean {
    const ease = delta === 0 ? 1 : 1 - Math.exp(-delta * 4.2);
    const lerp = (from: number, to: number) => MathUtils.lerp(from, to, ease);
    const settled = this.view.step(delta, this.running);

    const ventA = lerp(this.eased.ventA, this.state.vents.a === "open" ? 1 : 0);
    const ventB = lerp(this.eased.ventB, this.state.vents.b === "open" ? 1 : 0);
    if (Math.abs(ventA - this.eased.ventA) > 0.001 || Math.abs(ventB - this.eased.ventB) > 0.001) {
      this.renderer.shadowMap.needsUpdate = true;
    }
    this.eased.ventA = ventA;
    this.eased.ventB = ventB;
    for (const [vent, open, seen] of [[this.ventA, ventA, this.state.vents.a], [this.ventB, ventB, this.state.vents.b]] as const) {
      const [leaf, panel] = vent.children as [Object3D, Object3D];
      leaf.rotation.x = (vent.userData.tilt as number) - open * 0.62;
      if (panel.visible !== (seen === "unknown")) this.renderer.shadowMap.needsUpdate = true;
      panel.visible = seen === "unknown";
      leaf.visible = !panel.visible;
    }

    this.eased.moisture = lerp(this.eased.moisture, this.state.moisture ?? 45);
    const wet = MathUtils.clamp(this.eased.moisture / 60, 0, 1);
    this.materials.bed!.color.copy(DRY).lerp(MOIST, wet);
    const level = MathUtils.clamp(this.eased.moisture / 100, 0.001, 1);
    this.bedWater.visible = this.state.moisture !== null;
    this.bedWater.scale.y = level;
    this.bedWater.position.y = 0.1 + 0.23 * level;
    this.bedOutline.visible = this.state.selected;

    // Water may arrive softly. It ends when the record stops saying it runs.
    this.eased.water = this.state.water ? lerp(this.eased.water, 1) : 0;
    this.drops.visible = this.eased.water > 0.02;
    if (this.drops.visible) this.moveDrops();

    const dusk = lerp(this.eased.dusk, this.state.dusk ? 1 : 0);
    if (delta === 0 || Math.abs(dusk - this.eased.dusk) > 0.0005) this.paint(dusk);
    this.eased.dusk = dusk;
    return settled;
  }

  private moveDrops(): void {
    const helper = new Object3D();
    let index = 0;
    const field = this.state.view === "field";
    for (const seed of this.dropSeeds) {
      if (seed.field !== field) continue;
      for (let drop = 0; drop < 3; drop += 1) {
        const phase = (this.time.value * 1.5 + seed.offset + drop / 3) % 1;
        const shrink = phase > 0.85 ? (1 - phase) / 0.15 : 1;
        helper.position.set(seed.x, seed.y - phase * phase * 0.1, seed.z + phase * 0.26);
        helper.scale.setScalar(Math.max(0.01, shrink * this.eased.water * (0.5 + phase)));
        helper.updateMatrix();
        this.drops.setMatrixAt(index, helper.matrix);
        index += 1;
      }
    }
    this.drops.count = index;
    this.drops.instanceMatrix.needsUpdate = true;
  }

  private paint(mix: number): void {
    const between = (day: string, dusk: string) => new Color(day).lerp(new Color(dusk), mix);
    this.hemi.color.copy(between(DAY.sky, DUSK.sky));
    this.hemi.groundColor.copy(between(DAY.ground, DUSK.ground));
    this.hemi.intensity = MathUtils.lerp(DAY.hemi, DUSK.hemi, mix);
    this.sun.color.copy(between(DAY.sun, DUSK.sun));
    this.sun.intensity = MathUtils.lerp(DAY.sunPower, DUSK.sunPower, mix);
    this.sun.position.set(MathUtils.lerp(9, 11, mix), MathUtils.lerp(13, 6.5, mix),
                          MathUtils.lerp(8, 5, mix));
    this.materials.grass!.color.copy(between(DAY.grass, DUSK.grass));
    this.materials.soil!.color.copy(between(DAY.soil, DUSK.soil));
    this.materials.soilDeep!.color.copy(between(DAY.soilDeep, DUSK.soilDeep));
    this.materials.stone!.color.copy(between(DAY.stone, DUSK.stone));
    this.materials.frame!.color.copy(between(DAY.frame, DUSK.frame));
    this.materials.glass!.color.copy(between(DAY.glass, DUSK.glass));
    this.materials.glass!.opacity = MathUtils.lerp(DAY.glassOpacity, DUSK.glassOpacity, mix);
    this.materials.lamp!.emissiveIntensity = mix * 2.4;
    for (const lamp of this.lamps) lamp.intensity = DUSK.lamp * mix;
    this.renderer.shadowMap.needsUpdate = true;
  }

  private render(): void {
    if (!this.disposed) this.renderer.render(this.scene, this.camera);
  }

  dispose(): void {
    if (this.disposed) return;
    this.stop();
    this.disposed = true;
    this.scene.traverse((object) => {
      const mesh = object as Mesh;
      mesh.geometry?.dispose();
      if (object instanceof InstancedMesh) object.dispose();
      if (object instanceof LineSegments) (object.material as Material).dispose();
    });
    for (const material of Object.values(this.materials)) material.dispose();
    this.unknown?.map?.dispose();
    this.unknown?.dispose();
    this.sun.shadow.map?.dispose();
    this.scene.clear();
    this.renderer.dispose();
    this.renderer.forceContextLoss();
  }
}
