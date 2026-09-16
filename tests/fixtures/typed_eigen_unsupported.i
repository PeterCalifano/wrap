#include <typed_eigen.h>

namespace typed_eigen {

class UnsupportedTypedEigenFixture {
  UnsupportedTypedEigenFixture();
  Eigen::Matrix<bool, Eigen::Dynamic, Eigen::Dynamic> echoLogical(
      const Eigen::Matrix<bool, Eigen::Dynamic, Eigen::Dynamic>& values) const;
};

}
