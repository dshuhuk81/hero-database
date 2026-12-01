import data from "../data/artifact-recipe.json";
import { solveRecipe, suggestLocks } from "./artifactRecipe.js";

self.onmessage = ({ data: request }) => {
  const { id, ...opts } = request;
  const result = solveRecipe(data, opts);
  /* families are plain objects from the JSON; send only what the page shows */
  if (result && result.items) {
    result.items = result.items.map(x => ({ key: x.family.k, count: x.count }));
  }
  /* no recipe: offer effects the player could Fate-lock instead */
  const suggestions = result && result.total == null && opts.targets.length > 1
    ? suggestLocks(data, opts)
    : [];
  self.postMessage({ id, result, suggestions });
};
