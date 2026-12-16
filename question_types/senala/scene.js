export function frame(ctx, src, alt) {
  return ctx.h("div.qt-point-frame", ctx.h("img", { src, alt, draggable: false }));
}

export function marker(ctx, point, className = "", diameter = 0, content = null) {
  return ctx.h(`span.qt-point-marker${className}`, {
    style: {
      left: `${100 * point.x}%`,
      top: `${100 * point.y}%`,
      ...(diameter ? { width: `${diameter * 100}%`, height: `${diameter * 100}%` } : {}),
    },
  }, content);
}
