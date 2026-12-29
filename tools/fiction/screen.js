// The test exercises this behavior at two real viewport widths.
window.showRevision = (incoming) => {
  const view = document.getElementById('stock');
  if (incoming.revision < Number(view.dataset.revision)) return;
  view.dataset.revision = String(incoming.revision);
  view.textContent = String(incoming.quantity);
};
