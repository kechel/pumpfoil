import { uhr, spaeter } from "./uhr.mjs";
export default {
  writeText(o) {
    const t = (o.append && uhr.dateien.get(o.uri) || "") + o.text;
    uhr.dateien.set(o.uri, t); uhr.geschrieben.set(o.uri, t);
    spaeter(() => o.success && o.success());
  },
  readText(o) {
    spaeter(() => {
      if (uhr.dateien.has(o.uri)) { if (o.success) o.success({ text: uhr.dateien.get(o.uri).slice(0, 4096) }); }
      else if (o.fail) o.fail("nicht da", 301);
      if (o.complete) o.complete();
    });
  },
  move(o) {
    if (uhr.dateien.has(o.srcUri)) { uhr.dateien.set(o.dstUri, uhr.dateien.get(o.srcUri)); uhr.dateien.delete(o.srcUri); }
    spaeter(() => o.success && o.success());
  },
  delete(o) { uhr.dateien.delete(o.uri); spaeter(() => o.success && o.success()); },
};
