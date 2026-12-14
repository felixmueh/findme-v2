// Three.js scene for the selected-asset 3D preview. Imported lazily by
// ModelViewer.svelte so the main bundle does not carry Three.js.
import {
  Box3,
  BufferGeometry,
  Color,
  DirectionalLight,
  Group,
  HemisphereLight,
  Mesh,
  MeshStandardMaterial,
  Object3D,
  PerspectiveCamera,
  Scene,
  Sphere,
  Vector3,
  WebGLRenderer,
} from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { OBJLoader } from 'three/examples/jsm/loaders/OBJLoader.js'
import { STLLoader } from 'three/examples/jsm/loaders/STLLoader.js'

export type ModelFormat = 'stl' | 'obj'

export type ModelViewerHandle = {
  dispose: () => void
}

const VIEW_DIRECTION = new Vector3(0.45, 0.35, 1).normalize()
const FIELD_OF_VIEW = 35

export async function mountModelViewer(
  container: HTMLElement,
  url: string,
  format: ModelFormat,
  signal: AbortSignal,
): Promise<ModelViewerHandle> {
  const response = await fetch(url, { signal })
  if (!response.ok) throw new Error(`HTTP ${response.status}`)
  const model = parseModel(format, await response.arrayBuffer())
  signal.throwIfAborted()

  const material = new MeshStandardMaterial({ color: 0xb8b2a7, roughness: 0.62, metalness: 0.04 })
  model.traverse((node) => {
    if (node instanceof Mesh) node.material = material
  })
  // Print files are Z-up; Three.js is Y-up. OBJ exports are already Y-up.
  if (format === 'stl') model.rotation.x = -Math.PI / 2
  const bounds = centerModel(model)

  const scene = new Scene()
  scene.background = new Color(0x2b2d31)
  scene.add(model)
  scene.add(new HemisphereLight(0xffffff, 0x4a4540, 1.6))

  const camera = new PerspectiveCamera(FIELD_OF_VIEW, 1, bounds.radius / 100, bounds.radius * 100)
  // Light and target both ride on the camera, so the light always comes from
  // the same camera-space direction (0.35, 0.55, 1) whatever the model's scale.
  // The index-time thumbnails (backend/findme/model_render.py) use the same.
  const headlight = new DirectionalLight(0xffffff, 2.2)
  headlight.position.set(0.35, 0.55, 0)
  headlight.target.position.set(0, 0, -1)
  camera.add(headlight, headlight.target)
  scene.add(camera)

  const renderer = new WebGLRenderer({ antialias: true })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
  container.append(renderer.domElement)

  const controls = new OrbitControls(camera, renderer.domElement)
  const distance = bounds.radius / Math.sin(((FIELD_OF_VIEW / 2) * Math.PI) / 180)
  camera.position.copy(VIEW_DIRECTION).multiplyScalar(distance * 1.08)
  controls.target.set(0, 0, 0)
  controls.update()
  controls.saveState()

  const render = () => renderer.render(scene, camera)
  const resize = () => {
    const width = Math.max(container.clientWidth, 1)
    const height = Math.max(container.clientHeight, 1)
    renderer.setSize(width, height, false)
    camera.aspect = width / height
    camera.updateProjectionMatrix()
    render()
  }
  const resetView = () => {
    controls.reset()
    render()
  }
  controls.addEventListener('change', render)
  renderer.domElement.addEventListener('dblclick', resetView)
  const observer = new ResizeObserver(resize)
  observer.observe(container)
  resize()

  return {
    dispose() {
      observer.disconnect()
      renderer.domElement.removeEventListener('dblclick', resetView)
      controls.dispose()
      model.traverse((node) => {
        if (node instanceof Mesh) node.geometry.dispose()
      })
      material.dispose()
      renderer.dispose()
      renderer.domElement.remove()
    },
  }
}

function parseModel(format: ModelFormat, data: ArrayBuffer): Object3D {
  if (format === 'stl') {
    const geometry: BufferGeometry = new STLLoader().parse(data)
    if (!geometry.getAttribute('normal')) geometry.computeVertexNormals()
    return new Mesh(geometry)
  }
  const group: Group = new OBJLoader().parse(new TextDecoder().decode(data))
  group.traverse((node) => {
    if (node instanceof Mesh && !node.geometry.getAttribute('normal')) {
      node.geometry.computeVertexNormals()
    }
  })
  return group
}

/** Move the model's bounding-box centre to the origin; return its bounding sphere. */
function centerModel(model: Object3D): Sphere {
  model.updateMatrixWorld(true)
  const box = new Box3().setFromObject(model)
  if (box.isEmpty()) throw new Error('model has no geometry')
  model.position.sub(box.getCenter(new Vector3()))
  const sphere = box.getBoundingSphere(new Sphere())
  sphere.center.set(0, 0, 0)
  return sphere
}
