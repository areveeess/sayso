// load(id) returns a promise for one item
async function loadAll(ids, load) {
  const items = [];
  ids.forEach(async (id) => {
    items.push(await load(id));
  });
  return items;
}

module.exports = { loadAll };
