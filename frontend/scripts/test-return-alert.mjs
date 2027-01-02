// v1.70.0 — nhận ra lượt mở lại TerraTwin từ link trong tin cảnh báo (lib/returnAlert.ts).
import assert from "node:assert/strict";
import { returnViaAlert } from "../lib/returnAlert.ts";

assert.equal(returnViaAlert("?src=alert&via=email"), "email");
assert.equal(returnViaAlert("?src=alert&via=PUSH"), "push");
assert.equal(returnViaAlert("?src=alert"), "khac");
assert.equal(returnViaAlert("?src=alert&via=<script>"), "khac");      // không đưa chuỗi lạ vào số đo
assert.equal(returnViaAlert("?via=email"), null);
assert.equal(returnViaAlert(""), null);
console.log("test-return-alert: ok");
