const Module = require("node:module");
const path = require("node:path");

const originalResolveFilename = Module._resolveFilename;
const srcRoot = path.resolve(__dirname, "..", ".test-dist", "src");

Module._resolveFilename = function (request, parent, isMain, options) {
  if (typeof request === "string" && request.startsWith("@/")) {
    const mapped = path.join(srcRoot, request.slice(2));
    return originalResolveFilename.call(this, mapped, parent, isMain, options);
  }
  return originalResolveFilename.call(this, request, parent, isMain, options);
};
