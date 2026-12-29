export const legacy = () => ({part:"ANVIL",quantity:3});
export const current = () => ({...legacy(),revision:9});
export function strictV1(row){
  if (Object.keys(row).sort().join(",")!=="part,quantity") throw Error("unknown field");
  return row.quantity;
}
export const tolerantV2 = row => row.quantity;
