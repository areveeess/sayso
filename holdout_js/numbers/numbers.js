// text looks like "10,20,30"
function parseNumbers(text) {
  if (text === "") {
    return [];
  }
  return text.split(",").map(parseInt);
}

function average(text) {
  const numbers = parseNumbers(text);
  if (numbers.length === 0) {
    return 0;
  }
  return numbers.reduce((a, b) => a + b, 0) / numbers.length;
}

module.exports = { parseNumbers, average };
