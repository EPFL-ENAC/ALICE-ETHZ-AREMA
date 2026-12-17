<template>
  <div
    ref="container"
    class="axonometry-3d"
    role="img"
    :aria-label="t('axonometry_3d_hint')"
    @pointerdown="onPointerDown"
    @pointermove="onPointerMove"
    @pointerleave="onPointerLeave"
    @click.capture="onClick"
  />
</template>

<script setup lang="ts">
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import glbUrl from '@/assets/axonometry.glb?url';

interface Props {
  colors: Record<string, { stroke: string; fill: string; cursor: string }>;
}

const props = defineProps<Props>();
const emit = defineEmits<{ hover: [beId: string] }>();

const { t } = useI18n();
const container = useTemplateRef<HTMLDivElement>('container');

// Plain variables, not refs: Vue proxies would slow three.js down.
let renderer: THREE.WebGLRenderer | undefined;
let controls: OrbitControls | undefined;
let resizeObserver: ResizeObserver | undefined;
const scene = new THREE.Scene();
const camera = new THREE.OrthographicCamera();
const raycaster = new THREE.Raycaster();
// one mesh per element and face colour, userData { be: 'be5', role: 'f' | 's' | 'w' }: the colours the
// drawing gives faces, filled with the element's fill or stroke colour, or white
const meshes: THREE.Mesh[] = [];
let frameSize = 1;
let downAt: { x: number; y: number } | undefined;

function render() {
  if (renderer) renderer.render(scene, camera);
}

function resize() {
  const el = container.value;
  if (!el || !renderer) return;
  const { clientWidth: w, clientHeight: h } = el;
  const aspect = w / h;
  camera.left = (-frameSize * aspect) / 2;
  camera.right = (frameSize * aspect) / 2;
  camera.top = frameSize / 2;
  camera.bottom = -frameSize / 2;
  camera.updateProjectionMatrix();
  renderer.setSize(w, h);
  render();
}

function applyColors() {
  for (const mesh of meshes) {
    const c = props.colors[mesh.userData.be];
    if (!c) continue;
    const role = mesh.userData.role;
    (mesh.material as THREE.MeshBasicMaterial).color.set(
      role === 'f' ? c.fill : role === 's' ? c.stroke : '#ffffff',
    );
    ((mesh.children[0] as THREE.LineSegments).material as THREE.LineBasicMaterial).color.set(
      c.stroke,
    );
  }
  render();
}

function pick(evt: PointerEvent | MouseEvent): string {
  const el = container.value;
  if (!el) return '';
  const rect = el.getBoundingClientRect();
  const pointer = new THREE.Vector2(
    ((evt.clientX - rect.left) / rect.width) * 2 - 1,
    -((evt.clientY - rect.top) / rect.height) * 2 + 1,
  );
  raycaster.setFromCamera(pointer, camera);
  return raycaster.intersectObjects(meshes, false)[0]?.object.userData.be ?? '';
}

function onPointerDown(evt: PointerEvent) {
  downAt = { x: evt.clientX, y: evt.clientY };
}

function onPointerMove(evt: PointerEvent) {
  if (evt.buttons) return; // rotating
  const beId = pick(evt);
  if (container.value) container.value.style.cursor = props.colors[beId]?.cursor ?? 'grab';
  emit('hover', beId);
}

function onPointerLeave() {
  emit('hover', '');
}

function onClick(evt: MouseEvent) {
  // a drag that rotated the model, or a click beside the active elements, must not open the parent's menu
  const dragged = downAt && Math.hypot(evt.clientX - downAt.x, evt.clientY - downAt.y) > 4;
  const beId = dragged ? '' : pick(evt);
  if (props.colors[beId]?.cursor !== 'pointer') {
    evt.stopPropagation();
    return;
  }
  emit('hover', beId);
}

onMounted(async () => {
  const el = container.value;
  if (!el) return;
  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(window.devicePixelRatio);
  el.appendChild(renderer.domElement);

  const gltf = await new GLTFLoader().loadAsync(glbUrl);
  if (!renderer) return; // unmounted while loading
  gltf.scene.traverse((obj) => {
    if (obj.userData.role === 'lines') {
      // the dashed lines, lighter than the drawing's black so that they do not outweigh the model
      ((obj as THREE.LineSegments).material as THREE.LineBasicMaterial).color.set('#999999');
      return;
    }
    if (!(obj instanceof THREE.Mesh)) return;
    // unlit, so that the colours are the drawing's
    obj.material = new THREE.MeshBasicMaterial({
      polygonOffset: true, // keeps the edges drawn on top of the faces
      polygonOffsetFactor: 1,
      polygonOffsetUnits: 1,
    });
    const lines = new THREE.LineSegments(
      new THREE.EdgesGeometry(obj.geometry, 30),
      new THREE.LineBasicMaterial(),
    );
    obj.add(lines);
    meshes.push(obj);
  });
  scene.add(gltf.scene);

  // Isometric start, like the drawing; the model's z-up world (a, b, z) is glTF (b, z, -a).
  const box = new THREE.Box3().setFromObject(gltf.scene);
  const centre = box.getCenter(new THREE.Vector3());
  const radius = box.getBoundingSphere(new THREE.Sphere()).radius;
  camera.position.copy(centre).add(new THREE.Vector3(1, 1, -1).setLength(radius * 2));
  camera.near = 0.1;
  camera.far = radius * 4;
  camera.lookAt(centre);
  camera.updateMatrixWorld();
  // frame the model's height as seen from the camera, not its height in the world
  const view = new THREE.Box3();
  const v = new THREE.Vector3();
  for (const mesh of meshes) {
    const pos = mesh.geometry.attributes.position as THREE.BufferAttribute;
    for (let i = 0; i < pos.count; i++) {
      view.expandByPoint(
        v
          .fromBufferAttribute(pos, i)
          .applyMatrix4(mesh.matrixWorld)
          .applyMatrix4(camera.matrixWorldInverse),
      );
    }
  }
  frameSize = (view.max.y - view.min.y) * 1.04;
  // look at the middle of what is seen, so the model is centred vertically
  const mid = view.getCenter(new THREE.Vector3()).applyMatrix4(camera.matrixWorld);
  const shift = mid.sub(centre).projectOnPlane(camera.getWorldDirection(v));
  camera.position.add(shift);
  centre.add(shift);

  controls = new OrbitControls(camera, renderer.domElement);
  controls.target.copy(centre);
  controls.addEventListener('change', render);
  controls.update();

  resizeObserver = new ResizeObserver(resize);
  resizeObserver.observe(el);
  applyColors();
});

watch(() => props.colors, applyColors);

onBeforeUnmount(() => {
  resizeObserver?.disconnect();
  controls?.dispose();
  scene.traverse((obj) => {
    if (obj instanceof THREE.Mesh || obj instanceof THREE.LineSegments) {
      obj.geometry.dispose();
      (obj.material as THREE.Material).dispose();
    }
  });
  renderer?.dispose();
  renderer = undefined;
});
</script>

<style scoped>
.axonometry-3d {
  width: 100%;
  height: 800px;
  max-height: 80vh;
  cursor: grab;
  touch-action: none;
}
</style>
