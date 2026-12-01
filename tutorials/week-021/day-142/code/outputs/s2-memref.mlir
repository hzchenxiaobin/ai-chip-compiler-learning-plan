module {
  llvm.func @malloc(i64) -> !llvm.ptr
  func.func @kernel_tiled(%arg0: memref<4x6xf32, strided<[6, 1]>>, %arg1: memref<6x3xf32, strided<[3, 1]>>) -> memref<4x3xf32> attributes {llvm.emit_c_interface} {
    %0 = builtin.unrealized_conversion_cast %arg0 : memref<4x6xf32, strided<[6, 1]>> to !llvm.struct<(ptr, ptr, i64, array<2 x i64>, array<2 x i64>)>
    %1 = builtin.unrealized_conversion_cast %arg1 : memref<6x3xf32, strided<[3, 1]>> to !llvm.struct<(ptr, ptr, i64, array<2 x i64>, array<2 x i64>)>
    %cst = arith.constant 0.000000e+00 : f32
    %c2 = arith.constant 2 : index
    %c6 = arith.constant 6 : index
    %c3 = arith.constant 3 : index
    %c4 = arith.constant 4 : index
    %c1 = arith.constant 1 : index
    %c0 = arith.constant 0 : index
    %2 = llvm.mlir.constant(4 : index) : i64
    %3 = llvm.mlir.constant(3 : index) : i64
    %4 = llvm.mlir.constant(1 : index) : i64
    %5 = llvm.mlir.constant(12 : index) : i64
    %6 = llvm.mlir.zero : !llvm.ptr
    %7 = llvm.getelementptr %6[%5] : (!llvm.ptr, i64) -> !llvm.ptr, f32
    %8 = llvm.ptrtoint %7 : !llvm.ptr to i64
    %9 = llvm.call @malloc(%8) : (i64) -> !llvm.ptr
    %10 = llvm.mlir.undef : !llvm.struct<(ptr, ptr, i64, array<2 x i64>, array<2 x i64>)>
    %11 = llvm.insertvalue %9, %10[0] : !llvm.struct<(ptr, ptr, i64, array<2 x i64>, array<2 x i64>)> 
    %12 = llvm.insertvalue %9, %11[1] : !llvm.struct<(ptr, ptr, i64, array<2 x i64>, array<2 x i64>)> 
    %13 = llvm.mlir.constant(0 : index) : i64
    %14 = llvm.insertvalue %13, %12[2] : !llvm.struct<(ptr, ptr, i64, array<2 x i64>, array<2 x i64>)> 
    %15 = llvm.insertvalue %2, %14[3, 0] : !llvm.struct<(ptr, ptr, i64, array<2 x i64>, array<2 x i64>)> 
    %16 = llvm.insertvalue %3, %15[3, 1] : !llvm.struct<(ptr, ptr, i64, array<2 x i64>, array<2 x i64>)> 
    %17 = llvm.insertvalue %3, %16[4, 0] : !llvm.struct<(ptr, ptr, i64, array<2 x i64>, array<2 x i64>)> 
    %18 = llvm.insertvalue %4, %17[4, 1] : !llvm.struct<(ptr, ptr, i64, array<2 x i64>, array<2 x i64>)> 
    %19 = builtin.unrealized_conversion_cast %18 : !llvm.struct<(ptr, ptr, i64, array<2 x i64>, array<2 x i64>)> to memref<4x3xf32>
    cf.br ^bb1(%c0 : index)
  ^bb1(%20: index):  // 2 preds: ^bb0, ^bb17
    %21 = arith.cmpi slt, %20, %c4 : index
    cf.cond_br %21, ^bb2, ^bb18
  ^bb2:  // pred: ^bb1
    cf.br ^bb3(%c0 : index)
  ^bb3(%22: index):  // 2 preds: ^bb2, ^bb16
    %23 = arith.cmpi slt, %22, %c3 : index
    cf.cond_br %23, ^bb4, ^bb17
  ^bb4:  // pred: ^bb3
    cf.br ^bb5(%c0 : index)
  ^bb5(%24: index):  // 2 preds: ^bb4, ^bb15
    %25 = arith.cmpi slt, %24, %c6 : index
    cf.cond_br %25, ^bb6, ^bb16
  ^bb6:  // pred: ^bb5
    %26 = arith.addi %20, %c2 : index
    %27 = arith.minsi %26, %c4 : index
    %28 = arith.addi %22, %c2 : index
    %29 = arith.minsi %28, %c3 : index
    cf.br ^bb7(%20 : index)
  ^bb7(%30: index):  // 2 preds: ^bb6, ^bb14
    %31 = builtin.unrealized_conversion_cast %30 : index to i64
    %32 = arith.cmpi slt, %30, %27 : index
    cf.cond_br %32, ^bb8, ^bb15
  ^bb8:  // pred: ^bb7
    cf.br ^bb9(%22 : index)
  ^bb9(%33: index):  // 2 preds: ^bb8, ^bb13
    %34 = builtin.unrealized_conversion_cast %33 : index to i64
    %35 = arith.cmpi slt, %33, %29 : index
    cf.cond_br %35, ^bb10, ^bb14
  ^bb10:  // pred: ^bb9
    cf.br ^bb11(%c0, %cst : index, f32)
  ^bb11(%36: index, %37: f32):  // 2 preds: ^bb10, ^bb12
    %38 = builtin.unrealized_conversion_cast %36 : index to i64
    %39 = arith.cmpi slt, %36, %c6 : index
    cf.cond_br %39, ^bb12, ^bb13
  ^bb12:  // pred: ^bb11
    %40 = llvm.extractvalue %0[1] : !llvm.struct<(ptr, ptr, i64, array<2 x i64>, array<2 x i64>)> 
    %41 = llvm.mlir.constant(6 : index) : i64
    %42 = llvm.mul %31, %41  : i64
    %43 = llvm.add %42, %38  : i64
    %44 = llvm.getelementptr %40[%43] : (!llvm.ptr, i64) -> !llvm.ptr, f32
    %45 = llvm.load %44 : !llvm.ptr -> f32
    %46 = llvm.extractvalue %1[1] : !llvm.struct<(ptr, ptr, i64, array<2 x i64>, array<2 x i64>)> 
    %47 = llvm.mlir.constant(3 : index) : i64
    %48 = llvm.mul %38, %47  : i64
    %49 = llvm.add %48, %34  : i64
    %50 = llvm.getelementptr %46[%49] : (!llvm.ptr, i64) -> !llvm.ptr, f32
    %51 = llvm.load %50 : !llvm.ptr -> f32
    %52 = arith.mulf %45, %51 : f32
    %53 = arith.addf %37, %52 : f32
    %54 = arith.addi %36, %c1 : index
    cf.br ^bb11(%54, %53 : index, f32)
  ^bb13:  // pred: ^bb11
    %55 = llvm.extractvalue %18[1] : !llvm.struct<(ptr, ptr, i64, array<2 x i64>, array<2 x i64>)> 
    %56 = llvm.mlir.constant(3 : index) : i64
    %57 = llvm.mul %31, %56  : i64
    %58 = llvm.add %57, %34  : i64
    %59 = llvm.getelementptr %55[%58] : (!llvm.ptr, i64) -> !llvm.ptr, f32
    llvm.store %37, %59 : f32, !llvm.ptr
    %60 = arith.addi %33, %c1 : index
    cf.br ^bb9(%60 : index)
  ^bb14:  // pred: ^bb9
    %61 = arith.addi %30, %c1 : index
    cf.br ^bb7(%61 : index)
  ^bb15:  // pred: ^bb7
    %62 = arith.addi %24, %c3 : index
    cf.br ^bb5(%62 : index)
  ^bb16:  // pred: ^bb5
    %63 = arith.addi %22, %c2 : index
    cf.br ^bb3(%63 : index)
  ^bb17:  // pred: ^bb3
    %64 = arith.addi %20, %c2 : index
    cf.br ^bb1(%64 : index)
  ^bb18:  // pred: ^bb1
    return %19 : memref<4x3xf32>
  }
}

