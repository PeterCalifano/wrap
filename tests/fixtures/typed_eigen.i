#include <typed_eigen.h>

namespace typed_eigen {

class TypedEigenFixture {
  TypedEigenFixture();
  Eigen::Matrix<uint8_t, Eigen::Dynamic, Eigen::Dynamic> echoBytes(
      const Eigen::Matrix<uint8_t, Eigen::Dynamic, Eigen::Dynamic>& values) const;
  Eigen::Matrix<std::uint8_t, Eigen::Dynamic, Eigen::Dynamic> echoStdBytes(
      const Eigen::Matrix<std::uint8_t, Eigen::Dynamic, Eigen::Dynamic>& values) const;
  Eigen::Matrix<float, Eigen::Dynamic, Eigen::Dynamic> echoSingles(
      const Eigen::Matrix<float, Eigen::Dynamic, Eigen::Dynamic>& values) const;
  Eigen::Matrix<uint64_t, Eigen::Dynamic, 1> echoOffsets(
      const Eigen::Matrix<uint64_t, Eigen::Dynamic, 1>& values) const;
  Eigen::Matrix<std::int16_t, 2, 3> echoFixed(
      const Eigen::Matrix<std::int16_t, 2, 3>& values) const;
};

}
