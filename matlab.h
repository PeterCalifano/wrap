/* ----------------------------------------------------------------------------

 * GTSAM Copyright 2010, Georgia Tech Research Corporation,
 * Atlanta, Georgia 30332-0415
 * All Rights Reserved
 * Authors: Frank Dellaert, et al. (see THANKS for the full author list)

 * See LICENSE for the license information

 * -------------------------------------------------------------------------- */

/**
 * @file matlab.h
 * @brief header file to be included in MATLAB wrappers
 * @date 2008
 * @author Frank Dellaert
 * @author Alex Cunningham
 * @author Andrew Melim
 * @author Richard Roberts
 *
 * wrapping and unwrapping is done using specialized templates, see
 * http://www.cplusplus.com/doc/tutorial/templates.html
 */

#include <Eigen/Core>

// Declare the types of GTSAM here, because most projects with a wrapper do not use GTSAM. Its own
// headers declare the same Eigen types, so a project can also include them.
namespace gtsam
{
    using Matrix = Eigen::MatrixXd;
    using Vector = Eigen::VectorXd;
    using Point2 = Eigen::Vector2d;
    using Point3 = Eigen::Vector3d;
} // namespace gtsam

using gtsam::Matrix;
using gtsam::Point2;
using gtsam::Point3;
using gtsam::Vector;

#include <mex.h>

#include <cstddef>
#include <cstdint>
#include <iostream>
#include <limits>
#include <list>
#include <map>
#include <memory>
#include <optional>
#include <set>
#include <sstream>
#include <streambuf>
#include <string>
#include <type_traits>
#include <typeinfo>
#include <utility>

using namespace std;

// start GTSAM Specifics /////////////////////////////////////////////////
// to enable Matrix and Vector constructor for SharedGaussian:
#define GTSAM_MAGIC_GAUSSIAN
// end GTSAM Specifics /////////////////////////////////////////////////

#if defined(__LP64__) || defined(_WIN64)
// 64-bit
#define mxUINT32OR64_CLASS mxUINT64_CLASS
#else
#define mxUINT32OR64_CLASS mxUINT32_CLASS
#endif

// "Unique" key to signal calling the matlab object constructor with a raw pointer
// to a shared pointer of the same C++ object type as the MATLAB type.
// Also present in utilities.h
static const std::uint64_t ptr_constructor_key =
    (std::uint64_t('G') << 56) |
    (std::uint64_t('T') << 48) |
    (std::uint64_t('S') << 40) |
    (std::uint64_t('A') << 32) |
    (std::uint64_t('M') << 24) |
    (std::uint64_t('p') << 16) |
    (std::uint64_t('t') << 8) |
    (std::uint64_t('r'));

//*****************************************************************************
// Utilities
//*****************************************************************************

// Replacement streambuf for cout that writes to the MATLAB console
// Thanks to http://stackoverflow.com/a/249008
class mstream : public std::streambuf
{
  protected:
    virtual std::streamsize xsputn(const char *s, std::streamsize n)
    {
        mexPrintf("%.*s", n, s);
        return n;
    }
    virtual int overflow(int c = EOF)
    {
        if (c != EOF)
        {
            mexPrintf("%.1s", &c);
        }
        return 1;
    }
};

namespace gtwrap
{

    class CoutRedirect
    {
      public:
        CoutRedirect()
            : outbuf_(std::cout.rdbuf(&mout_)),
              previous_(activeRedirect())
        {
            activeRedirect() = this;
        }

        ~CoutRedirect()
        {
            restore();
        }

        void restore()
        {
            if (outbuf_)
            {
                std::cout.rdbuf(outbuf_);
                outbuf_ = nullptr;
                if (activeRedirect() == this)
                {
                    activeRedirect() = previous_;
                }
            }
        }

        static void restoreActive()
        {
            while (activeRedirect())
            {
                activeRedirect()->restore();
            }
        }

      private:
        static CoutRedirect *&activeRedirect()
        {
            static CoutRedirect *active = nullptr;
            return active;
        }

        mstream mout_;
        std::streambuf *outbuf_;
        CoutRedirect *previous_;
    };

    void MexErrMsgTxt(const char *str)
    {
        CoutRedirect::restoreActive();
        mexErrMsgTxt(str);
    }

    void MexErrMsgIdAndTxt(const char *id, const char *str)
    {
        CoutRedirect::restoreActive();
        mexErrMsgIdAndTxt(id, str);
    }

    void DestroyArray(mxArray *&array)
    {
        if (array)
        {
            mxDestroyArray(array);
            array = nullptr;
        }
    }

    std::string ExceptionMessage(mxArray *exception)
    {
        if (!exception)
        {
            return "";
        }

        mxArray *message = mxGetProperty(exception, 0, "message");
        if (!message)
        {
            return "";
        }

        char *data = mxArrayToString(message);
        DestroyArray(message);
        if (!data)
        {
            return "";
        }

        std::string result(data);
        mxFree(data);
        return result;
    }

    void ReportMatlabException(mxArray *exception, const char *fallback)
    {
        std::string message = ExceptionMessage(exception);
        DestroyArray(exception);
        if (message.empty())
        {
            MexErrMsgTxt(fallback);
        }
        MexErrMsgTxt(("wrap: MATLAB proxy construction failed: " + message).c_str());
    }

} // namespace gtwrap

void error(const char *str)
{
    gtwrap::MexErrMsgIdAndTxt("wrap:error", str);
}

mxArray *scalar(mxClassID classid)
{
    mwSize dims[1];
    dims[0] = 1;
    return mxCreateNumericArray(1, dims, classid, mxREAL);
}

void checkScalar(const mxArray *array, const char *str)
{
    if (!array)
        gtwrap::MexErrMsgIdAndTxt("wrap:notAScalar", str);
    int m = mxGetM(array), n = mxGetN(array);
    if (m != 1 || n != 1)
        gtwrap::MexErrMsgIdAndTxt("wrap:notAScalar", str);
}

template <typename T>
mxClassID integralClassId()
{
    static_assert(std::is_integral<T>::value, "T must be integral");
    if (std::is_signed<T>::value)
    {
        switch (sizeof(T))
        {
        case 1:
            return mxINT8_CLASS;
        case 2:
            return mxINT16_CLASS;
        case 4:
            return mxINT32_CLASS;
        case 8:
            return mxINT64_CLASS;
        default:
            break;
        }
    }
    else
    {
        switch (sizeof(T))
        {
        case 1:
            return mxUINT8_CLASS;
        case 2:
            return mxUINT16_CLASS;
        case 4:
            return mxUINT32_CLASS;
        case 8:
            return mxUINT64_CLASS;
        default:
            break;
        }
    }
    return mxUINT32OR64_CLASS;
}

template <typename T>
mxArray *wrapIntegralScalar(const T &value)
{
    mxArray *result = scalar(integralClassId<T>());
    *reinterpret_cast<T *>(mxGetData(result)) = value;
    return result;
}

/**
 * @brief Return the MATLAB storage class for a supported Eigen scalar.
 * @tparam Scalar Scalar type supported by the MATLAB wrapper generator.
 * @return Matching real MATLAB numeric class identifier.
 */
template <typename Scalar>
constexpr mxClassID eigenClassId()
{
    // Match the scalar spellings accepted by the MATLAB wrapper generator.
    static_assert(
        std::is_same_v<Scalar, double> || std::is_same_v<Scalar, float> ||
        std::is_same_v<Scalar, int> || std::is_same_v<Scalar, std::size_t> ||
        std::is_same_v<Scalar, std::int8_t> || std::is_same_v<Scalar, std::uint8_t> ||
        std::is_same_v<Scalar, std::int16_t> || std::is_same_v<Scalar, std::uint16_t> ||
        std::is_same_v<Scalar, std::int32_t> || std::is_same_v<Scalar, std::uint32_t> ||
        std::is_same_v<Scalar, std::int64_t> || std::is_same_v<Scalar, std::uint64_t>,
        "unsupported typed Eigen scalar");
    if constexpr (std::is_same_v<Scalar, double>)
        return mxDOUBLE_CLASS;
    else if constexpr (std::is_same_v<Scalar, float>)
        return mxSINGLE_CLASS;
    else
        return integralClassId<Scalar>();
}

//*****************************************************************************
// Check arguments
//*****************************************************************************

void checkArguments(const string &name, int nargout, int nargin, int expected)
{
    stringstream err;
    err << name << " expects " << expected << " arguments, not " << nargin;
    if (nargin != expected)
        error(err.str().c_str());
}

//*****************************************************************************
// wrapping C++ basic types in MATLAB arrays
//*****************************************************************************

// default wrapping throws an error: only basic types are allowed in wrap
template <typename Class>
mxArray *wrap(const Class &value)
{
    if constexpr (std::is_integral<Class>::value)
    {
        return wrapIntegralScalar(value);
    }
    else
    {
        error("wrap internal error: attempted wrap of invalid type");
        return 0;
    }
}

/**
 * Wrap a C++ optional as either MATLAB [] or the normally wrapped value.
 *
 * The callback keeps ownership policy in the generated wrapper: scalar and
 * matrix values are copied into MATLAB arrays, while wrapped class values can
 * be copied into a shared_ptr-backed MATLAB proxy.
 */
template <typename Class, typename Wrapper>
mxArray* wrap_optional(const std::optional<Class>& value, Wrapper&& wrapper) {
  if (!value) return mxCreateDoubleMatrix(0, 0, mxREAL);
  return std::forward<Wrapper>(wrapper)(*value);
}

// specialization to string
// wraps into a character array
template <>
mxArray *wrap<string>(const string &value)
{
    return mxCreateString(value.c_str());
}

// specialization to char
template <>
mxArray *wrap<char>(const char &value)
{
    return wrapIntegralScalar(value);
}

// specialization to unsigned char
template <>
mxArray *wrap<unsigned char>(const unsigned char &value)
{
    return wrapIntegralScalar(value);
}

// specialization to bool
template <>
mxArray *wrap<bool>(const bool &value)
{
    mxArray *result = scalar(mxUINT32OR64_CLASS);
    *(bool *)mxGetData(result) = value;
    return result;
}

// specialization to int
template <>
mxArray *wrap<int>(const int &value)
{
    return wrapIntegralScalar(value);
}

// specialization to double -> just double
template <>
mxArray *wrap<double>(const double &value)
{
    return mxCreateDoubleScalar(value);
}

// Wrap a fixed-size Eigen matrix or vector as a MATLAB double array.
template <typename Derived>
mxArray* wrapFixedSizeEigen(const Eigen::MatrixBase<Derived>& value) {
  static_assert(std::is_same<typename Derived::Scalar, double>::value,
                "MATLAB wrappers only support double-valued Eigen aliases");
  const mwSize rows = static_cast<mwSize>(value.rows());
  const mwSize cols = static_cast<mwSize>(value.cols());
  mxArray* result = mxCreateDoubleMatrix(rows, cols, mxREAL);
  double* data = mxGetPr(result);
  for (mwSize j = 0; j < cols; ++j) {
    for (mwSize i = 0; i < rows; ++i, ++data) {
      *data = value(static_cast<Eigen::Index>(i),
                    static_cast<Eigen::Index>(j));
    }
  }
  return result;
}

// wrap a const Eigen vector into a double vector
mxArray *wrap_Vector(const gtsam::Vector &v)
{
    int m = v.size();
    mxArray *result = mxCreateDoubleMatrix(m, 1, mxREAL);
    double *data = mxGetPr(result);
    for (int i = 0; i < m; i++)
        data[i] = v(i);
    return result;
}

// specialization to Eigen vector -> double vector
template <>
mxArray *wrap<gtsam::Vector>(const gtsam::Vector &v)
{
    return wrap_Vector(v);
}

// specialization to Eigen vector -> double vector
template <>
mxArray *wrap<gtsam::Point2>(const gtsam::Point2 &v)
{
    return wrap_Vector(v);
}

// specialization to Eigen vector -> double vector
template <>
mxArray *wrap<gtsam::Point3>(const gtsam::Point3 &v)
{
    return wrap_Vector(v);
}

// wrap a const Eigen MATRIX into a double matrix
mxArray *wrap_Matrix(const gtsam::Matrix &A)
{
    int m = A.rows(), n = A.cols();
#ifdef DEBUG_WRAP
    mexPrintf("wrap_Matrix called with A = \n", m, n);
    cout << A << endl;
#endif
    mxArray *result = mxCreateDoubleMatrix(m, n, mxREAL);
    double *data = mxGetPr(result);
    // converts from column-major to row-major
    for (int j = 0; j < n; j++)
        for (int i = 0; i < m; i++, data++)
            *data = A(i, j);
    return result;
}

// specialization to Eigen MATRIX -> double matrix
template <>
mxArray *wrap<gtsam::Matrix>(const gtsam::Matrix &A)
{
    return wrap_Matrix(A);
}

/**
 * @brief Copy a typed Eigen matrix into an exact-class MATLAB array.
 * @tparam Derived Concrete column-major Eigen matrix type.
 * @param values Matrix whose scalar type and dimensions are preserved.
 * @return Newly allocated full, real MATLAB numeric matrix.
 */
template <typename Derived>
mxArray *wrap_eigen(const Eigen::MatrixBase<Derived> &values)
{
    using Scalar = typename Derived::Scalar;
    static_assert(!Derived::IsRowMajor,
                  "Typed Eigen MATLAB transport requires column-major storage");

    const Eigen::Index rows = values.rows();
    const Eigen::Index cols = values.cols();
    const auto maxDimension = static_cast<unsigned long long>(
        (std::numeric_limits<mwSize>::max)());
    if (rows < 0 || cols < 0 ||
        static_cast<unsigned long long>(rows) > maxDimension ||
        static_cast<unsigned long long>(cols) > maxDimension)
        error("wrap_eigen: matrix dimensions exceed MATLAB limits");

    mxArray *result = mxCreateNumericMatrix(
        static_cast<mwSize>(rows), static_cast<mwSize>(cols),
        eigenClassId<Scalar>(), mxREAL);
    Scalar *data = static_cast<Scalar *>(mxGetData(result));
    for (Eigen::Index i = 0; i < values.size(); ++i)
        data[i] = values.derived().data()[i];
    return result;
}

/// @brief Wrap the C++ enum to Matlab mxArray
/// @tparam T The C++ enum type
/// @param x C++ enum
/// @param classname Matlab enum classdef used to call Matlab constructor
template <typename T>
mxArray *wrap_enum(const T x, const std::string &classname)
{
    // create double array to store value in
    mxArray *a = mxCreateDoubleMatrix(1, 1, mxREAL);
    double *data = mxGetPr(a);
    data[0] = static_cast<double>(x);

    // convert to Matlab enumeration type
    mxArray *result = 0;

    if (mexCallMATLAB(1, &result, 1, &a, classname.c_str()) != 0 || !result)
    {
        mxDestroyArray(a);
        gtwrap::MexErrMsgTxt("wrap: failed converting enum value to MATLAB enumeration");
    }
    mxDestroyArray(a);

    return result;
}

//*****************************************************************************
// unwrapping MATLAB arrays into C++ basic types
//*****************************************************************************

template <typename T>
T myGetScalar(const mxArray *array);

// default unwrapping throws an error
// as wrap only supports passing a reference or one of the basic types
template <typename T>
T unwrap(const mxArray *array)
{
    if constexpr (std::is_integral<T>::value)
    {
        checkScalar(array, "unwrap<integer>");
        return myGetScalar<T>(array);
    }
    else
    {
        error("wrap internal error: attempted unwrap of invalid type");
        return T();
    }
}

/** Unwrap MATLAB [] as nullopt, or unwrap an engaged optional's value. */
template <typename Class, typename Unwrapper>
std::optional<Class> unwrap_optional(const mxArray* array,
                                     Unwrapper&& unwrapper) {
  if (mxIsEmpty(array)) return std::nullopt;
  return std::optional<Class>{
      std::forward<Unwrapper>(unwrapper)(array)};
}

/// @brief Unwrap from matlab array to C++ enum type
/// @tparam T The C++ enum type
/// @param array Matlab mxArray
template <typename T>
T unwrap_enum(const mxArray *array)
{
    // Make duplicate to remove const-ness
    mxArray *a = mxDuplicateArray(array);
    if (!a)
        gtwrap::MexErrMsgTxt("wrap: failed duplicating MATLAB enum value");

    // convert void* to int32* array
    mxArray *a_int32 = 0;
    if (mexCallMATLAB(1, &a_int32, 1, &a, "int32") != 0 || !a_int32)
    {
        mxDestroyArray(a);
        gtwrap::MexErrMsgTxt("wrap: failed converting MATLAB enum value to int32");
    }

    // Get the value in the input array
    int32_T *value = (int32_T *)mxGetData(a_int32);
    if (!value)
    {
        mxDestroyArray(a_int32);
        mxDestroyArray(a);
        gtwrap::MexErrMsgTxt("wrap: failed reading MATLAB enum value");
    }
    // cast int32 to enum type
    T result = static_cast<T>(*value);
    mxDestroyArray(a_int32);
    mxDestroyArray(a);
    return result;
}

// specialization to string
// expects a character array
// Warning: relies on mxChar==char
template <>
string unwrap<string>(const mxArray *array)
{
    char *data = mxArrayToString(array);
    if (data == NULL)
        error("unwrap<string>: not a character array");
    string str(data);
    mxFree(data);
    return str;
}

// Check for 64-bit, as Mathworks says mxGetScalar only good for 32 bit
template <typename T>
T myGetScalar(const mxArray *array)
{
    switch (mxGetClassID(array))
    {
    case mxINT64_CLASS:
        return (T) * (std::int64_t *)mxGetData(array);
    case mxUINT64_CLASS:
        return (T) * (std::uint64_t *)mxGetData(array);
    default:
        // hope for the best!
        return (T)mxGetScalar(array);
    }
}

// specialization to bool
template <>
bool unwrap<bool>(const mxArray *array)
{
    checkScalar(array, "unwrap<bool>");
    return myGetScalar<bool>(array);
}

// specialization to char
template <>
char unwrap<char>(const mxArray *array)
{
    checkScalar(array, "unwrap<char>");
    return myGetScalar<char>(array);
}

// specialization to unsigned char
template <>
unsigned char unwrap<unsigned char>(const mxArray *array)
{
    checkScalar(array, "unwrap<unsigned char>");
    return myGetScalar<unsigned char>(array);
}

// specialization to int
template <>
int unwrap<int>(const mxArray *array)
{
    checkScalar(array, "unwrap<int>");
    return myGetScalar<int>(array);
}

// specialization to double
template <>
double unwrap<double>(const mxArray *array)
{
    checkScalar(array, "unwrap<double>");
    return myGetScalar<double>(array);
}

// Unwrap a MATLAB double array into a fixed-size Eigen matrix or vector.
template <typename EigenType>
EigenType unwrapFixedSizeEigen(const mxArray* array) {
  static_assert(std::is_same<typename EigenType::Scalar, double>::value,
                "MATLAB wrappers only support double-valued Eigen aliases");
  static_assert(EigenType::RowsAtCompileTime != Eigen::Dynamic &&
                    EigenType::ColsAtCompileTime != Eigen::Dynamic,
                "unwrapFixedSizeEigen requires a fixed-size Eigen type");
  if (!mxIsDouble(array) || mxIsComplex(array) || mxIsSparse(array)) {
    error("unwrapFixedSizeEigen: not a full real double matrix");
  }

  const mwSize rows = mxGetM(array);
  const mwSize cols = mxGetN(array);
  if (rows != static_cast<mwSize>(EigenType::RowsAtCompileTime) ||
      cols != static_cast<mwSize>(EigenType::ColsAtCompileTime)) {
    error("unwrapFixedSizeEigen: matrix dimensions do not match C++ type");
  }

  const double* data = static_cast<const double*>(mxGetData(array));
  EigenType result;
  for (mwSize j = 0; j < cols; ++j) {
    for (mwSize i = 0; i < rows; ++i, ++data) {
      result(static_cast<Eigen::Index>(i), static_cast<Eigen::Index>(j)) =
          *data;
    }
  }
  return result;
}

// specialization to Eigen vector
template <>
gtsam::Vector unwrap<gtsam::Vector>(const mxArray *array)
{
    int m = mxGetM(array), n = mxGetN(array);
    // Sparse data holds only its nonzeros and complex data its imaginary part beside the real
    // one; neither is a dense real column that can be read as m doubles.
    if (!mxIsDouble(array) || mxIsComplex(array) || mxIsSparse(array) ||
        mxGetNumberOfDimensions(array) != 2 || n != 1)
        error("unwrap<vector>: expected an Nx1 full real double column vector");
#ifdef DEBUG_WRAP
    mexPrintf("unwrap< gtsam::Vector > called with %dx%d argument\n", m, n);
#endif
    double *data = (double *)mxGetData(array);
    gtsam::Vector v(m);
    for (int i = 0; i < m; i++, data++)
        v(i) = *data;
#ifdef DEBUG_WRAP
    cout << v << endl;
#endif
    return v;
}

// specialization to Point2
template <>
gtsam::Point2 unwrap<gtsam::Point2>(const mxArray *array)
{
    int m = mxGetM(array), n = mxGetN(array);
    // Sparse data holds only its nonzeros and complex data its imaginary part beside the real
    // one; neither is a dense real column that can be read as m doubles.
    if (!mxIsDouble(array) || mxIsComplex(array) || mxIsSparse(array) ||
        mxGetNumberOfDimensions(array) != 2 || n != 1)
        error("unwrap<vector>: expected an Nx1 full real double column vector");
#ifdef DEBUG_WRAP
    mexPrintf("unwrap< gtsam::Vector > called with %dx%d argument\n", m, n);
#endif
    double *data = (double *)mxGetData(array);
    gtsam::Vector v(m);
    for (int i = 0; i < m; i++, data++)
        v(i) = *data;
#ifdef DEBUG_WRAP
    cout << v << endl;
#endif
    return v;
}

// specialization to Point3
template <>
gtsam::Point3 unwrap<gtsam::Point3>(const mxArray *array)
{
    int m = mxGetM(array), n = mxGetN(array);
    // Sparse data holds only its nonzeros and complex data its imaginary part beside the real
    // one; neither is a dense real column that can be read as m doubles.
    if (!mxIsDouble(array) || mxIsComplex(array) || mxIsSparse(array) ||
        mxGetNumberOfDimensions(array) != 2 || n != 1)
        error("unwrap<vector>: expected an Nx1 full real double column vector");
#ifdef DEBUG_WRAP
    mexPrintf("unwrap< gtsam::Vector > called with %dx%d argument\n", m, n);
#endif
    double *data = (double *)mxGetData(array);
    gtsam::Vector v(m);
    for (int i = 0; i < m; i++, data++)
        v(i) = *data;
#ifdef DEBUG_WRAP
    cout << v << endl;
#endif
    return v;
}

// specialization to Eigen matrix
template <>
gtsam::Matrix unwrap<gtsam::Matrix>(const mxArray *array)
{
    // Same storage rule as the vector unwrap; mxGetN folds trailing dimensions into the columns.
    if (!mxIsDouble(array) || mxIsComplex(array) || mxIsSparse(array) ||
        mxGetNumberOfDimensions(array) != 2)
        error("unwrap<matrix>: expected a two-dimensional full real double matrix");
    int m = mxGetM(array), n = mxGetN(array);
#ifdef DEBUG_WRAP
    mexPrintf("unwrap< gtsam::Matrix > called with %dx%d argument\n", m, n);
#endif
    double *data = (double *)mxGetData(array);
    gtsam::Matrix A(m, n);
    // converts from row-major to column-major
    for (int j = 0; j < n; j++)
        for (int i = 0; i < m; i++, data++)
            A(i, j) = *data;
#ifdef DEBUG_WRAP
    cout << A << endl;
#endif
    return A;
}

/**
 * @brief Copy an exact-class MATLAB numeric matrix into a typed Eigen matrix.
 * @tparam EigenT Concrete ``Eigen::Matrix<Scalar, Rows, Cols>`` type.
 * @param array Full, real MATLAB matrix with the matching scalar class.
 * @return Eigen matrix with validated compile-time and runtime dimensions.
 */
template <typename EigenT>
EigenT unwrap_eigen(const mxArray *array)
{
    using Scalar = typename EigenT::Scalar;
    if (!array || mxGetNumberOfDimensions(array) != 2 ||
        mxIsComplex(array) || mxIsSparse(array) ||
        mxGetClassID(array) != eigenClassId<Scalar>())
        error("unwrap_eigen: expected a two-dimensional full real matrix with the exact scalar class");

    const mwSize matlabRows = mxGetM(array);
    const mwSize matlabCols = mxGetN(array);
    const auto maxIndex = static_cast<unsigned long long>(
        (std::numeric_limits<Eigen::Index>::max)());
    if (static_cast<unsigned long long>(matlabRows) > maxIndex ||
        static_cast<unsigned long long>(matlabCols) > maxIndex)
        error("unwrap_eigen: matrix dimensions exceed Eigen::Index");

    const Eigen::Index rows = static_cast<Eigen::Index>(matlabRows);
    const Eigen::Index cols = static_cast<Eigen::Index>(matlabCols);
    if constexpr (EigenT::RowsAtCompileTime != Eigen::Dynamic)
        if (rows != EigenT::RowsAtCompileTime)
            error("unwrap_eigen: MATLAB row count does not match the Eigen type");
    if constexpr (EigenT::ColsAtCompileTime != Eigen::Dynamic)
        if (cols != EigenT::ColsAtCompileTime)
            error("unwrap_eigen: MATLAB column count does not match the Eigen type");

    static_assert(!EigenT::IsRowMajor,
                  "Typed Eigen MATLAB transport requires column-major storage");
    EigenT result(rows, cols);
    const Scalar *data = static_cast<const Scalar *>(mxGetData(array));
    for (Eigen::Index i = 0; i < result.size(); ++i)
        result.data()[i] = data[i];
    return result;
}

// unwrap a MATLAB double matrix as a const Eigen matrix view without copying
template <typename MatrixView>
MatrixView unwrapMatrixView(const mxArray* array) {
  if (mxIsDouble(array)==false || mxIsComplex(array) || mxIsSparse(array))
    error("unwrapMatrixView: not a full real double matrix");
  const mwSize rows = mxGetM(array), cols = mxGetN(array);
  const auto maxIndex =
      static_cast<unsigned long long>((std::numeric_limits<Eigen::Index>::max)());
  if (static_cast<unsigned long long>(rows) > maxIndex ||
      static_cast<unsigned long long>(cols) > maxIndex) {
    error("unwrapMatrixView: matrix dimensions exceed Eigen::Index");
  }
  const Eigen::Index m = static_cast<Eigen::Index>(rows);
  const Eigen::Index n = static_cast<Eigen::Index>(cols);
#ifdef DEBUG_WRAP
  mexPrintf("unwrapMatrixView called with %lldx%lld argument\n",
            static_cast<long long>(m), static_cast<long long>(n));
#endif
  using Stride = Eigen::Stride<Eigen::Dynamic, Eigen::Dynamic>;
  using ConstMatrixMap = Eigen::Map<const gtsam::Matrix, 0, Stride>;
  const double* data = static_cast<const double*>(mxGetData(array));
  ConstMatrixMap map(data, m, n, Stride(m, 1));
  return MatrixView(map);
}

/*
 [create_object] creates a MATLAB proxy class object with a mexhandle
 in the self property. Matlab does not allow the creation of matlab
 objects from within mex files, hence we resort to an ugly trick: we
 invoke the proxy class constructor by calling MATLAB with a special
 uint64 value ptr_constructor_key and the pointer itself.  MATLAB
 allocates the object.  Then, the special constructor in our wrap code
 that is activated when the ptr_constructor_key is passed in passes
 the pointer back into a C++ function to add the pointer to its
 collector.  We go through this extra "C++ to MATLAB to C++ step" in
 order to be able to add to the collector could be in a different wrap
 module.
*/
mxArray *create_object(
    const std::string &classname,
    void *pointer,
    bool isVirtual,
    const char *rttiName,
    mxArray **constructionError = nullptr)
{
    mxArray *result = nullptr;
    mxArray *input[3] = {nullptr, nullptr, nullptr};
    int nargin = 2;
    // First input argument is pointer constructor key
    input[0] = mxCreateNumericMatrix(1, 1, mxUINT64_CLASS, mxREAL);
    *reinterpret_cast<std::uint64_t *>(mxGetData(input[0])) = ptr_constructor_key;
    // Second input argument is the pointer
    input[1] = mxCreateNumericMatrix(1, 1, mxUINT32OR64_CLASS, mxREAL);
    *reinterpret_cast<void **>(mxGetData(input[1])) = pointer;
    // If the class is virtual, use the RTTI name to look up the derived matlab type
    string derivedClassName = classname;
    if (isVirtual)
    {
        const mxArray *rttiRegistry = mexGetVariablePtr("global", "gtsamwrap_rttiRegistry");
        if (!rttiRegistry)
        {
            gtwrap::DestroyArray(input[0]);
            gtwrap::DestroyArray(input[1]);
            gtwrap::MexErrMsgTxt(
                "wrap:  RTTI registry is missing - it could have been cleared from the workspace."
                "  You can issue 'clear all' to completely clear the workspace, and next time a wrapped object is"
                " created the RTTI registry will be recreated.");
        }
        // A derived type that is missing from the interface files gets the declared class, as in
        // pybind11. This is not an error, but the methods of the derived type are not available.
        const mxArray *derivedNameMx = mxGetField(rttiRegistry, 0, rttiName);
        if (derivedNameMx)
            derivedClassName = unwrap<string>(derivedNameMx);
        input[2] = mxCreateString("void");
        nargin = 3;
    }
    // Call special pointer constructor, which sets 'self'
    mxArray *exception =
        mexCallMATLABWithTrap(1, &result, nargin, input, derivedClassName.c_str());
    // Deallocate our memory
    gtwrap::DestroyArray(input[0]);
    gtwrap::DestroyArray(input[1]);
    gtwrap::DestroyArray(input[2]);
    if (exception || !result)
    {
        if (constructionError)
        {
            *constructionError = exception;
        }
        else
        {
            gtwrap::ReportMatlabException(
                exception, "wrap: failed constructing MATLAB proxy object");
        }
        return nullptr;
    }
    return result;
}

/*
 When the user calls a method that returns a shared pointer, we create
 an ObjectHandle from the shared_pointer and return it as a proxy
 class to matlab.
*/
template <typename Class>
mxArray *wrap_shared_ptr(std::shared_ptr<Class> shared_ptr, const std::string &matlabName, bool isVirtual)
{
    // Create actual class object from out pointer
    mxArray *result;
    if (isVirtual)
    {
        std::shared_ptr<void> void_ptr(shared_ptr);
        result = create_object(matlabName, &void_ptr, isVirtual, typeid(*shared_ptr).name());
    }
    else
    {
        std::shared_ptr<Class> *heapPtr = new std::shared_ptr<Class>(shared_ptr);
        mexLock();
        mxArray *exception = nullptr;
        result = create_object(matlabName, heapPtr, isVirtual, "", &exception);
        if (exception || !result)
        {
            delete heapPtr;
            mexUnlock();
            gtwrap::ReportMatlabException(
                exception, "wrap: failed constructing MATLAB proxy object");
        }
    }
    return result;
}

template <typename Class>
std::shared_ptr<Class> unwrap_shared_ptr(const mxArray *obj, const string &propertyName)
{

    if (!obj)
        error("Parameter is not an Shared type: null MATLAB object.");
    mxArray *mxh = mxGetProperty(obj, 0, propertyName.c_str());
    if (!mxh)
        error(("Parameter is not an Shared type: missing property " + propertyName + ".").c_str());
    if (mxGetClassID(mxh) != mxUINT32OR64_CLASS || mxIsComplex(mxh) || mxGetM(mxh) != 1 || mxGetN(mxh) != 1)
        error(
            "Parameter is not an Shared type.");

    if (!mxGetData(mxh))
        error("Parameter is not an Shared type: null pointer storage.");
    std::shared_ptr<Class> *spp = *reinterpret_cast<std::shared_ptr<Class> **>(mxGetData(mxh));
    if (!spp)
        error("Parameter is not an Shared type: null shared pointer.");
    return *spp;
}

template <typename Class>
Class *unwrap_ptr(const mxArray *obj, const string &propertyName)
{

    if (!obj)
        error("Parameter is not a pointer type: null MATLAB object.");
    mxArray *mxh = mxGetProperty(obj, 0, propertyName.c_str());
    if (!mxh)
        error(("Parameter is not a pointer type: missing property " + propertyName + ".").c_str());
    if (mxGetClassID(mxh) != mxUINT32OR64_CLASS || mxIsComplex(mxh) || mxGetM(mxh) != 1 || mxGetN(mxh) != 1)
        error(
            "Parameter is not a pointer type.");
    if (!mxGetData(mxh))
        error("Parameter is not a pointer type: null pointer storage.");
    // The handle stores a heap-allocated std::shared_ptr<Class>* (see the
    // constructor collectors and unwrap_shared_ptr). Dereference it and return
    // the owned raw pointer; reinterpreting the storage address itself as a
    // Class* would hand back garbage.
    std::shared_ptr<Class> *spp =
        *reinterpret_cast<std::shared_ptr<Class> **>(mxGetData(mxh));
    if (!spp)
        error("Parameter is not a pointer type: null shared pointer.");
    return spp->get();
}

//// throw an error if unwrap_shared_ptr is attempted for an Eigen Vector
// template <>
// Vector unwrap_shared_ptr<Vector>(const mxArray* obj, const string& propertyName) {
//   bool unwrap_shared_ptr_Vector_attempted = false;
//   static_assert(unwrap_shared_ptr_Vector_attempted, "Vector cannot be unwrapped as a shared pointer");
//   return Vector();
// }

//// throw an error if unwrap_shared_ptr is attempted for an Eigen Matrix
// template <>
// Matrix unwrap_shared_ptr<Matrix>(const mxArray* obj, const string& propertyName) {
//   bool unwrap_shared_ptr_Matrix_attempted = false;
//   static_assert(unwrap_shared_ptr_Matrix_attempted, "Matrix cannot be unwrapped as a shared pointer");
//   return Matrix();
// }
