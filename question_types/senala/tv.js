import { frame, marker } from "./scene.js";

export function renderTV(canvas, q, ctx) {
  const stage = frame(ctx, q.data.scene, "Imagen donde se busca el objetivo");
  canvas.append(stage);
  return {
    reveal(reveal, players) {
      const { target, radius } = reveal.solution;
      stage.append(marker(ctx, target, ".is-target", 2 * radius));
      const playersById = new Map(players.map((player) => [player.id, player]));
      for (const [id, point] of Object.entries(reveal.answers)) {
        const player = playersById.get(id);
        if (player && point) stage.append(marker(ctx, point, ".is-player", 0, ctx.avatar(player, 42)));
      }
    },
  };
}
