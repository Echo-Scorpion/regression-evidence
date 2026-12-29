const {test,expect}=require("playwright/test");
const {writeFileSync}=require("node:fs");
test.describe("inventory",()=>{
  test("keeps newest revision",async ({page},info)=>{
    if(process.env.CONTROL==="skip")test.skip(true,"selected but unavailable");
    if(process.env.CONTROL==="expected")test.fail(true,"known issue");
    await page.setContent('<main><output id="stock" data-revision="0"></output></main>');
    await page.addScriptTag({path:"screen.js"});
    const width=await page.evaluate(()=>innerWidth);
    expect(width).toBe(info.project.name==="phone"?390:1024);
    const checkpoints=[];
    for(const [id,revision,quantity,wantRevision,wantQuantity] of [
      ["initial",8,0,8,0],["reconnect",9,3,9,3],["late response",8,0,9,3],["settled",9,3,9,3]
    ]) {
      await page.evaluate(([revision,quantity])=>showRevision({revision,quantity}),[revision,quantity]);
      const displayed=await page.locator("#stock").evaluate(el=>({
        revision:Number(el.dataset.revision),quantity:Number(el.textContent)
      }));
      const passed=displayed.revision===wantRevision&&displayed.quantity===wantQuantity;
      checkpoints.push({id,status:passed?"passed":"failed",evidence:{width,revision,quantity,displayed}});
      writeFileSync("view.json",JSON.stringify({
        disposition:passed?"kept-current":"stale-visible",checkpoints
      }));
      expect(displayed, id).toEqual({revision:wantRevision,quantity:wantQuantity});
    }
    if(process.env.CONTROL==="retry")expect(info.retry).toBe(1);
    if(process.env.CONTROL==="expected")expect(1).toBe(0);
  });
});
test.describe("unrelated",()=>{
  test("keeps newest revision",async()=>expect(2+2).toBe(4));
});
