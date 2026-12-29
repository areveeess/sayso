export function rename(user, name) {
  const copy = { ...user };
  copy.name = name;
  copy.address.updatedBy = name;
  return copy;
}
