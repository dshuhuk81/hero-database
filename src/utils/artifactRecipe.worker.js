import data from "../data/artifact-recipe.json";
import { solveRecipe } from "./artifactRecipe.js";

self.onmessage = ({ data: request }) => {
  const { id, ...opts } = request;
  const result = solveRecipe(data, opts);
  /* families are plain objects from the JSON; send only what the page shows */
  if (result && result.items) {
    result.items = result.items.map(x => ({ key: x.family.k, count: x.count }));
  }
  self.postMessage({ id, result });
};
