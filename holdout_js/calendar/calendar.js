const NAMES = ["January", "February", "March", "April", "May", "June", "July",
  "August", "September", "October", "November", "December"];

// date looks like "2026-03-15"
function describe(date) {
  const [year, month, day] = date.split("-").map(Number);
  return `${day} ${NAMES[month]} ${year}`;
}

function daysInMonth(year, month) {
  return new Date(year, month, 0).getDate();
}

module.exports = { describe, daysInMonth };
