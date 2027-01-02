import assert from "node:assert/strict";
import { isDeployed, prodVersion, releaseVersions } from "../src/versions.ts";

assert.deepEqual([0, 1, 8, 9, 10, 11, 19, 20, 21, 99, 100].map(prodVersion), [
  "v0.0",
  "v0.1",
  "v0.8",
  "v0.9",
  "v1.0",
  "v1.1",
  "v1.9",
  "v2.0",
  "v2.1",
  "v9.9",
  "v10.0",
]);
const row = (i, ...events) => ({
  version: "build-" + i,
  baseline: "image-" + (i - 1),
  image: "image-" + i,
  events: events.map((status) => ({
    status,
    time: new Date(i * 1000).toISOString(),
  })),
});
const history = [
  row(5),
  row(4, "deployment_failed", "restored"),
  row(3, "approved", "deployed", "rolled_back"),
  row(2, "approved", "deployed"),
  row(1, "deployed"),
];
assert.deepEqual(history.filter(isDeployed), [history[3], history[4]]);
const versions = releaseVersions(history);
assert.equal(versions.image("image-0"), "v0.0");
assert.equal(versions.image(history[2].baseline), "v0.2");
assert.equal(versions.builds.get("build-3"), "v0.3");
assert.equal(versions.builds.size, 3);
assert.equal(versions.next, "v0.4");
assert.equal(
  releaseVersions([row(1, "deployment_failed"), row(2)]).next,
  "v0.1",
);
assert.equal(releaseVersions([]).next, "v0.1");
