/** Where things are: the server to play on, its builds and its code. */

/** A DNS record of type SRV gives the game the port, so players type the name alone. */
export const address = 'play.bloodcraft.dev';
/** The only version that can join, so change it together with the server. */
export const version = '26.4.1';

export const source = 'https://github.com/GabeHirakawa/bloodcraft';

/** GitHub sends this to the newest build that passed every test. */
export const latest = `${source}/releases/latest/download`;
