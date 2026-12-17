import { greet } from './util';
import type { Options } from "./types.js";
export { greet };

const options: Options = { loud: false };
console.log(greet("web", options));
