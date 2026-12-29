const citizen = process.env.CITIZEN_ORIGIN || "http://127.0.0.1:5173";
export default {
  async rewrites() {
    return {
      fallback: [{ source: "/:path*", destination: citizen + "/:path*" }],
    };
  },
};
