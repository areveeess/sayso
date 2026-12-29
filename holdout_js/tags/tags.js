// tags look like { name: "sale" }
function addTag(tags, tag) {
  if (tags.includes(tag)) {
    return tags;
  }
  return [...tags, tag];
}

module.exports = { addTag };
