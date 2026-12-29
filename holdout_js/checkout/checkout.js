const { priceOf } = require("./prices.js");

const FREE_DELIVERY_FROM = 500; // rupees
const DELIVERY = 40; // rupees

// Returns the total to pay in rupees
function checkout(items) {
  const sum = items.reduce((total, item) => total + priceOf(item), 0);
  const delivery = sum >= FREE_DELIVERY_FROM ? 0 : DELIVERY;
  return sum / 100 + delivery;
}

module.exports = { checkout };
