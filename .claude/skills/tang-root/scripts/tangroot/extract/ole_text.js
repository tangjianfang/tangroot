// 用 word-extractor 从 .doc / .wps 取正文。用法：node ole_text.js <输入文件> <输出 json>
const fs = require("fs");
const WordExtractor = require("word-extractor");

const [input, output] = process.argv.slice(2);

(async () => {
  let payload;
  try {
    const doc = await new WordExtractor().extract(input);
    payload = { ok: true, text: doc.getBody() };
  } catch (err) {
    payload = { ok: false, error: String((err && err.message) || err) };
  }
  fs.writeFileSync(output, JSON.stringify(payload), "utf8");
})();
