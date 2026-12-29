import {describe,it} from "node:test";
import {strictEqual} from "node:assert/strict";
import {choose} from "./store.mjs";

describe("shipment",()=>{
  it("trace [phone]",()=>strictEqual(choose(9,8),9));
  it("trace [wide]",()=>strictEqual(choose(9,10),10));
  it.skip("disabled",()=>{throw Error("unreachable")});
  it.todo("pending");
});
describe("unrelated",()=>{
  it("trace [phone]",()=>strictEqual(2+2,4));
});
