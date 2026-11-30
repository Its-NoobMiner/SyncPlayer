import type { Metadata } from "next";
import Admin from "./workspace";

export const metadata: Metadata = { title: "Release studio preview" };

export default function Page() {
  return <Admin/>;
}
