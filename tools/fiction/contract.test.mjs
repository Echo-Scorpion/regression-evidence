import {legacy,current,strictV1,tolerantV2} from "./contract.mjs";
import {writeFileSync} from "node:fs";
const save=(name,disposition,points)=>writeFileSync(name+".json",JSON.stringify({
  disposition,checkpoints:Object.entries(points).map(([id,evidence])=>({id,status:"passed",evidence}))
}));
describe("compatibility",()=>{
  it("strict v1 reads candidate",()=>{
    expect(strictV1(legacy())).toBe(3);
    expect(()=>strictV1(current())).toThrow("unknown field");
    save("strict","break-detected",{"passing control":legacy(),"rejected payload":current()});
  });
  it("candidate reads v1",()=>{
    expect(tolerantV2(current())).toBe(3);
    expect(tolerantV2(legacy())).toBe(3);
    save("reverse","compatible",{"passing control":current(),"accepted payload":legacy()});
  });
});
let attempt=0;
describe("diagnostics",()=>{
  it("deliberate retry",{retry:1},()=>{attempt++;expect(attempt).toBeGreaterThan(1)});
  it.skip("optional phone",()=>expect(0).toBe(1));
  it.fails("known break",()=>expect(0).toBe(1));
});
