// Exercise the authored offline walkthrough and reports with a local, installed Playwright.
const {chromium}=require("playwright");
const path=require("node:path");
const fs=require("node:fs");
const {pathToFileURL}=require("node:url");
const assert=require("node:assert/strict");

(async ()=>{
  const browser=await chromium.launch({headless:true});
  const base=path.resolve(__dirname,"../demo");
  const screenshots=process.argv.includes("--screenshots");
  const captureDirectory=path.resolve(__dirname,"../work/screenshots");
  if(screenshots)fs.mkdirSync(captureDirectory,{recursive:true});
  try {
    const errors=[];
    for(const width of [360,1280]){
      const page=await browser.newPage({offline:true,viewport:{width,height:880}});
      page.on("pageerror",e=>errors.push(e.message));
      page.on("request",r=>{if(!r.url().startsWith("file:"))errors.push("nonlocal request")});
      for(const mode of ["index","broken","fixed","relapse","disrupted"]){
        await page.goto(pathToFileURL(path.join(base,mode+".html")).href);
        assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true,
                     mode+" overflow at "+width);
        assert.equal(await page.locator("h1").count(),1);
        assert.equal(await page.locator("script").count(),0);
        if(screenshots && ["index","fixed","disrupted"].includes(mode))
          await page.screenshot({path:path.join(captureDirectory,mode+"-"+width+".png")});
        if(mode==="index"){
          const hrefs=await page.locator("a").evaluateAll(links=>links.map(a=>a.getAttribute("href")));
          for(const link of hrefs)assert.ok(fs.existsSync(path.join(base,link)),link);
          const click=page.locator('a[href="disrupted.html"]');
          await click.focus();await page.keyboard.press("Enter");
          await page.waitForURL(/disrupted\.html$/);
          assert.match(await page.locator("main").innerText(),/missing-slot/);
        }else{
          const cards=page.locator("details");
          assert.equal(await cards.count(),6);
          const summary=cards.first().locator("summary");
          await summary.focus();await page.keyboard.press("Enter");
          assert.equal(await cards.first().getAttribute("open"),null);
          await page.keyboard.press("Space");
          assert.notEqual(await cards.first().getAttribute("open"),null);
          const body=await page.locator("main").innerText();
          assert.match(body,/break-detected/);
          if(mode==="disrupted"){
            assert.match(body,/duplicate-slot/);assert.match(body,/stale-target/);
          }
          if(mode==="fixed")assert.match(body,/Evidence complete/);
          else assert.match(body,/Review required/);
        }
      }
      await page.close();
    }
    assert.deepEqual(errors,[]);
    console.log("Offline links, keyboard, evidence and layout verified at 360 and 1280 px.");
  } finally {await browser.close()}
})().catch(error=>{console.error(error);process.exitCode=1});
