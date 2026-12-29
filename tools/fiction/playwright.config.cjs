module.exports = {
  testMatch: "screen.spec.cjs",
  projects: [
    {name:'wide', use:{viewport:{width:1024,height:768}}},
    {name:'phone', use:{viewport:{width:390,height:844}}}
  ],
  workers:1, retries:process.env.CONTROL==="retry"?1:0, timeout:120000,
  reporter:[['json',{outputFile:'playwright.json'}]],
  use: {offline:true}
};
