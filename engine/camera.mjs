import { PerspectiveCamera, Vector3 } from 'three';
import fs from 'node:fs';

const view = {
  dolly: [[5.7, 2.8, 8.0], [4.5, 2.7, 7.0]],
  orbit: [[4.5, 2.7, 7.0], [3.2, 3.2, 8.1]],
  reveal: [[5.9, 3.1, 8.2], [4.5, 2.7, 7.0]],
  tracking: [[3.8, 2.6, 7.4], [5.2, 3.0, 7.7]],
  wide: [[5.6, 3.4, 8.9], [4.9, 3.2, 8.8]],
  close: [[4.5, 2.5, 7.4], [4.0, 2.4, 6.5]],
};
const toBlender = ([x, y, z]) => [x, -z, y];
const scenes = JSON.parse(fs.readFileSync(0, 'utf8'));
const camera = new PerspectiveCamera(38, 9 / 16, 0.05, 150);
const target = new Vector3(0, 1.38, 0);
const points = [new Vector3(-0.9, 1.18, 0), new Vector3(0.95, 1.72, 0)];
camera.updateProjectionMatrix();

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
    if (camera.position.distanceTo(target) < 5 ||
        points.some(point => {
          const {x, y, z} = point.clone().project(camera);
          return Math.abs(x) > 0.9 || Math.abs(y) > 0.88 || Math.abs(z) > 1;
        })) {
      throw new Error(`Unsafe camera framing for scene ${index + 1}`);
    }
  }
  return {position: toBlender(startPoint), end_position: toBlender(end),
          target: toBlender(target.toArray()), vertical_fov: 38, easing: 'smoothstep'};
});
console.log(JSON.stringify(paths));
