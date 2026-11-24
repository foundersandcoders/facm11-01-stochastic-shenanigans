import { createApp } from './app.js';
import { createStore } from './lib/store.js';
import { createRng } from './lib/rng.js';

const port = Number(process.env.PORT ?? 3000);
// SEED makes "random" discounts reproducible (used by the e2e suite).
const rng = process.env.SEED ? createRng(Number(process.env.SEED)) : createRng();

createApp({ store: createStore({ rng }) }).listen(port, () => {
  console.log(`Stochastic Shenanigans Emporium open at http://localhost:${port}`);
});
