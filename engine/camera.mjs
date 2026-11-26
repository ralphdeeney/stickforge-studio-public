import { PerspectiveCamera, Vector3 } from 'three';
import fs from 'node:fs';

const view = {
  dolly: [[5.7, 2.8, 8.0], [4.5, 2.7, 7.0]],
  orbit: [[4.5, 2.7, 7.0], [4.4, 3.2, 9.7]],
  reveal: [[5.9, 3.1, 8.2], [4.5, 2.7, 7.0]],
  tracking: [[3.8, 2.6, 7.4], [5.2, 3.0, 7.7]],
  wide: [[5.6, 3.4, 8.9], [4.9, 3.2, 8.8]],
  close: [[4.5, 2.5, 7.4], [4.0, 2.4, 6.5]],
};
const toBlender = ([x, y, z]) => [x, -z, y];
const scenes = JSON.parse(fs.readFileSync(0, 'utf8'));
const camera = new PerspectiveCamera(38, 9 / 16, 0.05, 150);
const target = new Vector3(0, 1.38, 0);
const actorCenter = new Vector3(-0.9, 1.2, 0);
const cubeMin = new Vector3(0.38, 0.8, -0.92);
const cubeMax = new Vector3(1.84, 2.68, 0.38);
const cubeBounds = [cubeMin.x, cubeMax.x].flatMap(x =>
  [cubeMin.y, cubeMax.y].flatMap(y => [cubeMin.z, cubeMax.z].map(z => new Vector3(x, y, z))));

camera.updateProjectionMatrix();

let requiredScale = 1;
const paths = scenes.map((scene, index) => {
  const [start, end] = view[scene.shot];
  const previous = scenes[index - 1];
  const startPoint = previous?.environment === scene.environment ? view[previous.shot][1] : start;
  const startPosition = new Vector3(...startPoint);
  const endPosition = new Vector3(...end);
  for (let sample = 0; sample <= 8; sample++) {
    camera.position.copy(startPosition).lerp(endPosition, sample / 8);
    camera.lookAt(target);
    camera.updateMatrixWorld();
    const actorRight = new Vector3(1, 0, 0).transformDirection(camera.matrixWorld);
    const actorBounds = [-0.76, 0.76].flatMap(x => [-1.13, 1.13].map(y =>
      actorCenter.clone().addScaledVector(actorRight, x).add(new Vector3(0, y, 0))));
    if (camera.position.distanceTo(target) < 5) {
      throw new Error(`Camera is too close in scene ${index + 1}`);
    }
    for (const point of [...actorBounds, ...cubeBounds]) {
      const {x, y, z} = point.clone().project(camera);
      if (Math.abs(z) > 1) {
        throw new Error(`Action is outside camera depth in scene ${index + 1}`);
      }
      requiredScale = Math.max(requiredScale, Math.abs(x) / 0.91, Math.abs(y) / 0.88);
    }
  }
  return {position: toBlender(startPoint), end_position: toBlender(end),
          target: toBlender(target.toArray()), easing: 'smoothstep'};
});
const fov = 2 * Math.atan(requiredScale * Math.tan(38 * Math.PI / 360)) * 180 / Math.PI;
if (fov > 60) throw new Error('Camera cannot cover the action inside the supported field of view');
console.log(JSON.stringify(paths.map(path => ({...path, vertical_fov: fov}))));
