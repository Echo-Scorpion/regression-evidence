// Single-file node:test export. Skip and todo can arrive on test:pass.
import {relative} from "node:path";
export default async function* extract(source) {
  const events=[];
  let summary=null;
  for await(const {type,data:d} of source) {
    if (type==="test:pass"||type==="test:fail") {
      events.push({
        result:type, kind:d.details.type, level:d.nesting, name:d.name,
        file:relative(process.cwd(),d.file).replaceAll("\\","/"),
        line:d.line, column:d.column, skip:d.skip!==undefined&&d.skip!==false,
        todo:d.todo!==undefined&&d.todo!==false,
        failure:d.details.error?.failureType??null
      });
    }
    if (type==="test:summary"&&!d.file) {
      if (summary) throw Error("duplicate final summary");
      summary={success:d.success,counts:d.counts};
    }
  }
  yield JSON.stringify({format:"node-events-1",node:process.versions.node,events,summary});
}
