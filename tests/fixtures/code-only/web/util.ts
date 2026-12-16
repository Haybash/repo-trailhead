import type { Options } from './types';

export function greet(name: string, options: Options): string {
  return options.loud ? `HELLO ${name}` : `hello ${name}`;
}
