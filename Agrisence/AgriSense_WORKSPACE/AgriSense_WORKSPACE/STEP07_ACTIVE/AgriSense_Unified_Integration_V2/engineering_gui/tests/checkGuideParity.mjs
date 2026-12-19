import { readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, "..");
const portable = path.join(ROOT, "ENGINEERING_STUDIO_USER_AND_INTEGRATION_GUIDE.md");
const canonical = path.resolve(ROOT, "..", "docs", "M3", "parallel", "P3-engineering-gui", "ENGINEERING_STUDIO_USER_AND_INTEGRATION_GUIDE.md");

const portableBytes = await readFile(portable);
try {
  const canonicalBytes = await readFile(canonical);
  if (!portableBytes.equals(canonicalBytes)) {
    console.error(`guide parity FAILED: ${portable} differs from ${canonical}`);
    process.exit(1);
  }
  console.log(`guide parity OK: ${canonicalBytes.length} bytes`);
} catch (error) {
  if (error.code === "ENOENT") {
    console.log(`guide parity not applicable in standalone extraction: ${canonical} is absent`);
  } else {
    throw error;
  }
}
