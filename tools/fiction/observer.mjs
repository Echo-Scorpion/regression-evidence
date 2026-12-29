import {writeFileSync} from "node:fs";
import {relative} from "node:path";
export default class Observe {
  rows=[];
  onTestCaseResult(t) {
    const d=t.diagnostic();
    const groups=[];
    let parent=t.parent;
    while(parent && parent.type==="suite"){
      groups.unshift(parent.name);
      parent=parent.parent;
    }
    this.rows.push({
      file:relative(process.cwd(),t.module.moduleId).replaceAll("\\","/"),
      groups, name:t.name, state:t.result().state, expectedFailure:t.options.fails===true,
      retryCount:d?.retryCount??null, flaky:d?.flaky??null,repeatCount:d?.repeatCount??null
    });
  }
  onTestRunEnd(modules,errors,reason) {
    writeFileSync("vitest.json",JSON.stringify({
      vitest:process.env.FIXTURE_VITEST,reason,errors:errors.length,rows:this.rows
    }));
  }
}
