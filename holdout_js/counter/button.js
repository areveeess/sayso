const { Counter } = require("./counter.js");

function makeButton() {
  const counter = new Counter();
  return { onClick: counter.click, total: () => counter.clicks };
}

module.exports = { makeButton };
